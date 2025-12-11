import abc
import json
import os
import secrets
import tempfile
import typing
import uuid
import zipfile

import pyminizip
import semver
from django.core.exceptions import ObjectDoesNotExist
from django.core.files import File
from django.db import models
from django.utils.crypto import get_random_string
from django.utils.translation import gettext_lazy as _

from measuring.configuration.argosconfigfile import ArgosConfigFileEncrypt
from measuring.configuration.provision import get_argos_http_ssl_cert_data
from measuring.importing.argos import ArgosMeasuringInstrumentUpdateEnvelope
from measuring.models import MeasuringInstrument, _get_instrument_type_field
from measuring.utils.argos.encryption import encrypt_data_from_server
from system.exceptions import (
    PatchConfirmInstrumentAlreadyConfirmed,
    PatchConfirmInstrumentNotProvisionedYet,
    SystemUpdateAllocateException,
    SystemUpdateAllocateInstrumentNotProvisionedYet,
    SystemUpdateAllocateInstrumentTypeDoesNotMatch,
    SystemUpdateAllocateInstrumentVersionDoesNotMatch,
)
from utils.django.validators import SemVerValidator
from utils.general import batch_copy_data


class ArgosRelease(models.Model):
    version = models.CharField(verbose_name=_("Version"), max_length=255, unique=True)
    dependencies = models.JSONField(
        verbose_name=_("Dependencies"), default=dict, blank=True
    )
    created_at = models.DateTimeField(verbose_name=_("Created at"), auto_now_add=True)

    class Meta:
        verbose_name = _("ARGOS Release")
        verbose_name_plural = _("ARGOS Releases")
        ordering = ["-version"]

    def __str__(self):
        return self.version


def measuring_instrument_patch_file_directory_path(instance, filename):
    return (
        "system/measuring_instrument_patches/"
        f"{instance.measuring_instrument.serial}/{instance.patch.uuid}/{filename}"
    )


class MeasuringInstrumentPatch(models.Model):
    measuring_instrument = models.ForeignKey(
        "measuring.MeasuringInstrument",
        on_delete=models.CASCADE,
        related_name="patches",
    )
    patch = models.ForeignKey(
        "system.Patch",
        on_delete=models.CASCADE,
        related_name="measuring_instrument_patch",
    )
    created_at = models.DateTimeField(_("Created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Updated at"), auto_now=True)
    applied = models.BooleanField(_("Applied"), default=False)
    old_system_user_password = models.CharField(
        verbose_name=_("Old system user password"), max_length=128
    )
    new_system_user_password = models.CharField(
        verbose_name=_("Pending new system user password"), max_length=128
    )
    file = models.FileField(
        _("File"),
        upload_to=measuring_instrument_patch_file_directory_path,
        max_length=255,
        editable=False,
    )

    class Meta:
        verbose_name = _("Measuring instrument patch")
        verbose_name_plural = _("Measuring instrument patches")

    def __str__(self):
        return f"{self.measuring_instrument}: Patch {self.patch}"

    @property
    def level(self):
        return self.patch.level

    def save(self, *args, **kwargs):
        if not self.new_system_user_password:
            self.new_system_user_password = get_random_string(length=16)
        try:
            if self.measuring_instrument and self.measuring_instrument.status:
                self.old_system_user_password = (
                    self.measuring_instrument.status.system_user_password
                )
        except ObjectDoesNotExist:
            pass
        return super().save(*args, **kwargs)

    def confirm(self):
        if self.applied:
            raise PatchConfirmInstrumentAlreadyConfirmed(
                self.patch, self.measuring_instrument
            )
        self.applied = True
        if not self.measuring_instrument.is_provision_completed:
            raise PatchConfirmInstrumentNotProvisionedYet(
                self.patch, self.measuring_instrument
            )
        self.measuring_instrument.status.system_user_password = (
            self.new_system_user_password
        )
        self.save(update_fields=["applied"])
        self.measuring_instrument.status.save(update_fields=["system_user_password"])

    def unconfirm(self):
        self.applied = False
        if not self.measuring_instrument.is_provision_completed:
            raise PatchConfirmInstrumentNotProvisionedYet(
                self.patch, self.measuring_instrument
            )
        self.measuring_instrument.status.system_user_password = (
            self.old_system_user_password
        )
        self.save(update_fields=["applied"])
        self.measuring_instrument.status.save(update_fields=["system_user_password"])

    def get_system_user_passwords(self) -> typing.List:
        passwords = [self.old_system_user_password] + list(
            self.measuring_instrument.patches.order_by("-patch__level")
            .filter(patch__level__lt=self.patch.level)
            .exclude(new_system_user_password=self.old_system_user_password)
            .values_list("new_system_user_password", flat=True)
            .distinct()
        )
        if self.patch.level != 1:
            try:
                origin_password = self.measuring_instrument.patches.get(
                    patch__level=1
                ).old_system_user_password
            except ObjectDoesNotExist:
                pass
            else:
                if origin_password != self.old_system_user_password:
                    passwords.append(origin_password)
        return passwords

    def get_configuration_data(self):
        data = {}
        if self.patch.include_http_certificate_and_key:
            data.update(get_argos_http_ssl_cert_data())
        data["new_system_user_password"] = self.new_system_user_password
        content = ArgosConfigFileEncrypt.encrypt_content(
            json.dumps(data),
            server_private_key=self.measuring_instrument.server_private_key,
            device_public_key=self.measuring_instrument.device_public_key,
        )
        return content


def measuring_instrument_update_file_directory_path(instance, filename):
    return (
        "system/measuring_instrument_updates/"
        f"{instance.measuring_instrument.serial}/{instance.update.uuid}/{filename}"
    )


class MeasuringInstrumentUpdate(models.Model):
    measuring_instrument = models.ForeignKey(
        "measuring.MeasuringInstrument",
        on_delete=models.CASCADE,
        related_name="updates",
    )
    update = models.ForeignKey(
        "system.Update",
        on_delete=models.CASCADE,
        related_name="measuring_instrument_update",
    )
    created_at = models.DateTimeField(_("Created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Updated at"), auto_now=True)
    applied = models.BooleanField(_("Applied"), default=False)
    file = models.FileField(
        _("File"),
        upload_to=measuring_instrument_update_file_directory_path,
        max_length=255,
        editable=False,
    )

    class Meta:
        verbose_name = _("Measuring instrument update")
        verbose_name_plural = _("Measuring instrument updates")

    def __str__(self):
        return f"{self.measuring_instrument}: Update {self.update}"


def patch_file_directory_path(instance, filename):
    return f"system/patches/{instance.instrument_type}/{instance.uuid}/{filename}"


class BaseUpdate(models.Model):
    """Can be a Patch or an Update"""

    uuid = models.UUIDField(_("UUID"), default=uuid.uuid4, unique=True)
    instrument_type = _get_instrument_type_field()
    version_expr = models.CharField(
        _("Version match expression"),
        max_length=64,
        validators=[SemVerValidator()],
    )
    description = models.TextField(_("Description"))
    created_at = models.DateTimeField(_("Created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Updated at"), auto_now=True)
    file = models.FileField(
        _("File"),
        upload_to=patch_file_directory_path,
        max_length=255,
        editable=True,
    )

    class Meta:
        abstract = True

    @abc.abstractmethod
    def _allocate_for_instrument(
        self, measuring_instrument: MeasuringInstrument, **kwargs
    ):
        """Logic to process a system update's allocation to a measuring instrument"""
        pass

    def allocate_for_instrument(
        self, measuring_instrument: MeasuringInstrument, **kwargs
    ):
        if not measuring_instrument.instrument_type == self.instrument_type:
            raise SystemUpdateAllocateInstrumentTypeDoesNotMatch(
                measuring_instrument=measuring_instrument, system_update=self
            )
        if not measuring_instrument.version or not self.match_measuring_instrument(
            measuring_instrument
        ):
            raise SystemUpdateAllocateInstrumentVersionDoesNotMatch(
                measuring_instrument=measuring_instrument, system_update=self
            )
        if not measuring_instrument.is_provision_completed:
            raise SystemUpdateAllocateInstrumentNotProvisionedYet(
                measuring_instrument=measuring_instrument, system_update=self
            )
        return self._allocate_for_instrument(measuring_instrument, **kwargs)

    def allocate(self):
        measuring_instrument_system_updates = []
        for measuring_instrument in MeasuringInstrument.objects.filter(
            instrument_type=self.instrument_type
        ):
            if (
                not measuring_instrument.is_provision_completed
                or not measuring_instrument.version
                or not self.match_measuring_instrument(measuring_instrument)
            ):
                continue
            measuring_instrument_system_updates.append(
                self.allocate_for_instrument(measuring_instrument)
            )
        return measuring_instrument_system_updates

    def match_measuring_instrument(self, measuring_instrument: MeasuringInstrument):
        try:
            return semver.match(
                measuring_instrument.version.lstrip("v"), self.version_expr
            )
        except ValueError:
            return False


class Patch(BaseUpdate):
    level = models.PositiveIntegerField(_("Patch level"))
    include_http_certificate_and_key = models.BooleanField(
        _("Include http certificate and key"), default=False
    )
    measuring_instruments = models.ManyToManyField(
        MeasuringInstrument, related_name="+", through=MeasuringInstrumentPatch
    )

    class Meta:
        verbose_name = _("Patch")
        verbose_name_plural = _("Patches")
        ordering = ["-level"]
        unique_together = ("level", "instrument_type")

    def __str__(self):
        return f"Patch<{self.level}> ({self.instrument_type} {self.version_expr})"

    def allocate_for_instrument(
        self, measuring_instrument: MeasuringInstrument, patch_file=None
    ):
        return super().allocate_for_instrument(
            measuring_instrument, patch_file=patch_file
        )

    def _allocate_for_instrument(
        self, measuring_instrument: MeasuringInstrument, patch_file=None
    ) -> MeasuringInstrumentPatch:
        defaults = {}
        if patch_file:
            defaults["file"] = patch_file

        (
            measuring_instrument_patch,
            _created,
        ) = MeasuringInstrumentPatch.objects.update_or_create(
            patch=self,
            measuring_instrument=measuring_instrument,
            defaults=defaults,
        )
        return measuring_instrument_patch


class Update(BaseUpdate):
    version = models.CharField(_("Version"), max_length=28, unique=True)
    measuring_instruments = models.ManyToManyField(
        MeasuringInstrument, related_name="+", through=MeasuringInstrumentUpdate
    )

    class Meta:
        verbose_name = _("Update")
        verbose_name_plural = _("Updates")
        ordering = ["-version"]
        unique_together = ("version", "instrument_type")

    def __str__(self):
        return f"Update<{self.version}> ({self.instrument_type} {self.version_expr})"

    def _allocate_for_instrument(
        self, measuring_instrument: MeasuringInstrument, **kwargs
    ) -> MeasuringInstrumentUpdate:
        with tempfile.TemporaryDirectory() as temp_dir:
            with zipfile.ZipFile(self.file.open("rb"), "r") as zf:
                zf.extractall(temp_dir)
            file_list = []
            archive_name_list = []

            for root, _dirs, files in os.walk(temp_dir):
                for file in files:
                    full_file_path = os.path.join(root, file)
                    relative_path = os.path.relpath(
                        os.path.dirname(full_file_path), temp_dir
                    )
                    file_list.append(full_file_path)
                    archive_name_list.append(
                        "" if relative_path == "." else relative_path
                    )

            if not file_list:
                raise ValueError("No files extracted from the ZIP archive.")

            random_password = secrets.token_urlsafe()
            encrypted_password, signature = encrypt_data_from_server(
                data=json.dumps(
                    {"serial": measuring_instrument.serial, "key": random_password}
                ),
                device_public_key=measuring_instrument.device_public_key,
                server_private_key=measuring_instrument.server_private_key,
            )
            envelope = ArgosMeasuringInstrumentUpdateEnvelope(
                serial=measuring_instrument.serial,
                key=encrypted_password,
                signature=signature,
            )

            protected_zip_path = os.path.join(temp_dir, "protected_update.zip")
            pyminizip.compress_multiple(
                file_list, archive_name_list, protected_zip_path, random_password, 9
            )

            finalized_update_filename = "argos_update_v{}__{}_{}.argos".format(
                self.version, measuring_instrument.serial, measuring_instrument.version
            )
            finalized_update_file_path = os.path.join(
                temp_dir, finalized_update_filename
            )

            with open(finalized_update_file_path, "wb") as finalized_update_file:
                envelope.to_file(finalized_update_file)
                finalized_update_file.write(b"\n")

                with open(protected_zip_path, "rb") as protected_zip_file:
                    batch_copy_data(protected_zip_file, finalized_update_file)

            with open(finalized_update_file_path, "rb") as finalized_update_file:
                instrument_update = MeasuringInstrumentUpdate.objects.create(
                    measuring_instrument=measuring_instrument,
                    update=self,
                    file=File(finalized_update_file, name=finalized_update_filename),
                )

        return instrument_update

    def allocate_for_instrument(
        self, measuring_instrument: MeasuringInstrument, **kwargs
    ):
        if not self.file:
            raise SystemUpdateAllocateException(
                measuring_instrument,
                system_update=self,
                default_message=(
                    "Update object has no file. Upload a file to this update object"
                    " first."
                ),
            )

        if measuring_instrument.updates.filter(update__version=self.version).exists():
            raise SystemUpdateAllocateException(
                measuring_instrument,
                system_update=self,
                default_message=(
                    "An update with this version already exists for this instrument"
                    f" ({measuring_instrument.serial})"
                ),
            )
        super().allocate_for_instrument(measuring_instrument, **kwargs)
