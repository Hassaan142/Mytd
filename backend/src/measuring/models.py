# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import copy
import datetime
import itertools
import json
import logging
import operator
import os
import sys
import typing
import uuid
from abc import abstractmethod
from collections import defaultdict
from copy import deepcopy
from io import TextIOWrapper
from typing import BinaryIO

import numpy as np
import pytz
from django.apps import apps
from django.conf import settings
from django.contrib import admin
from django.contrib.gis.db import models as gis_models
from django.contrib.postgres.fields import ArrayField, HStoreField
from django.contrib.postgres.validators import ArrayMinLengthValidator
from django.core.exceptions import ValidationError
from django.core.files import File
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import models
from django.db.models import Manager, Q, UniqueConstraint
from django.db.models.signals import pre_save
from django.dispatch import receiver
from django.forms import model_to_dict
from django.utils import timezone
from django.utils.crypto import get_random_string
from django.utils.timezone import make_aware
from django.utils.translation import gettext_lazy as _
from django_cryptography.fields import encrypt
from google.protobuf.json_format import MessageToDict
from track_counting import __version__ as COUNTING_VERSION
from track_counting.component.active_tracks import ActiveTracks
from track_counting.component.counting_status import CountingStatus
from track_counting.component.detected_object import DetectedObject
from track_counting.component.protobuf import events_pb2
from track_counting.exceptions import TrackCountingException
from track_counting.pedestrian_key_points_track import PedestrianKeyPointsTrack
from track_counting.settings import COUNTRY_CODE_GERMANY, DEFAULT_CAMERA_PITCH_ANGLE
from track_counting.track_counting import process_src_file
from user_tasks.models import UserTaskStatus

from measuring.analysis import MeasurementDataAnalysisQuerySet
from measuring.configuration.argosconfigfile import ArgosConfigFileEncrypt
from measuring.configuration.exceptions import (
    MeasuringInstrumentArgosMissingProvision,
    MeasuringInstrumentConfigurationNotSupported,
    MeasuringInstrumentRMSNotArgosDevice,
    MeasuringInstrumentRMSNotSupported,
    MeasuringInstrumentTeltonikaOperationError,
)
from measuring.configuration.teltonika import TeltonikaClient
from measuring.data.models import ArgosAnalysisTrackObject, ArgosMeasurementObject
from measuring.defaults import DEFAULT_GUI_ADMIN_USERNAME
from measuring.exceptions import (
    ArgosMeasurementUploadBrokenCountingFileException,
    ArgosMeasurementUploadBrokenMotFileException,
    ArgosMeasurementUploadTrackCountingFailed,
    MeasurementUploadBrokenFileException,
)
from measuring.export.csv import (
    CSV_EXPORTER_DEFAULT_CHUNK_SIZE,
    MeasurementExcelCsvExporterFactory,
    MeasurementUnixCsvExporterFactory,
)
from measuring.importing.argos import (
    ArgosDataFileParser,
    ArgosEnvelope,
    ArgosMeasurementFile,
    ArgosPolygon,
    ArgosPortLine,
    ArgosRdpConfigurationFileModifier,
    ArgosTrackCountingConfig,
    ArgosTrackingResultProcessor,
    ArgosVehicleClasses,
    ArgosXmlConfigurationFileModifier,
)
from measuring.importing.base import EmptyCountingFileException
from measuring.managers import (
    AirGreenMeasurementDataSetManager,
    AirGreenMeasurementManager,
    ArgosMeasurementDataSetManager,
    ArgosMeasurementManager,
    MeasuringSiteManager,
)
from measuring.model_fields import (
    ArgosDistanceField,
    ArgosODFilterField,
    ArgosPermanentImportProcessingStageField,
    ArgosPolygonField,
    ArgosPortLineField,
    ArgosTrackCountingConfigField,
    KinesisDataEntryField,
    MeasuringInstrumentTeltonikaRMSInfoField,
    MeasuringObjectDirectionsField,
    get_billing_rate_per_hour_field,
    get_measuring_instrument_field,
    get_measuring_site_field,
)
from measuring.query import MeasuringInstrumentQuerySet, MeasuringSiteQuerySet
from measuring.reporting.reporter.pdf import get_pdf_reporter
from measuring.reporting.reporter.xls import get_xls_reporter
from measuring.utils.argos.datastructures import ArgosODFilter
from measuring.utils.argos.encryption import decrypt_data_from_device
from measuring.utils.argos.polygons import ArgosPolygons
from measuring.utils.argos.port_lines import ArgosPortLines
from measuring.utils.argos.rdp_track_counting_file_writer import (
    RDPTrackCountingFileWriter,
)
from measuring.utils.datastructures import (
    AnalysisEventsType,
    ArgosAnalysisTrack,
    ArgosMeasuringInstrumentOperationMode,
    ArgosPermanentImportProcessingStage,
    InstrumentTeltonikaRMSInfo,
    MeasuringObjectMultiDirection,
    MeasuringObjectVehicleClass,
)
from utils.aws.iot import IoTClient
from utils.django.fields import DataClassJsonField, ExpiryFileField, ExpiryFileFieldFile
from utils.django.models import ABCModelBase
from utils.django.validators import (
    RSAPrivateKeyValidator,
    RSAPublicKeyValidator,
    SubKeysValidator,
    UniqueValuesValidator,
)
from utils.general import calculate_difference_in_hours, select_latest_version
from utils.geo import (
    COUNTRY_CHOICES,
    get_static_map_with_centered_marker,
    reverse_geocode,
)
from utils.io import fp_to_iterable, iterable_to_stream
from utils.storages import storage_file_exists

logger = logging.getLogger(__name__)

ARGOS_INSTRUMENT_TYPE = "argos"
AIR_GREEN_INSTRUMENT_TYPE = "airgreen"

MEASURING_INSTRUMENT_CHOICES = (
    (
        ARGOS_INSTRUMENT_TYPE,
        "ARGOS",
    ),
    (
        AIR_GREEN_INSTRUMENT_TYPE,
        "AIR GREEN",
    ),
)

LOW_VIDEO_QUALITY = "low"
HIGH_VIDEO_QUALITY = "high"
ULTRA_HIGH_VIDEO_QUALITY = "ultra_high"

VIDEO_QUALITY_CHOICES = (
    (
        LOW_VIDEO_QUALITY,
        LOW_VIDEO_QUALITY,
    ),
    (
        HIGH_VIDEO_QUALITY,
        HIGH_VIDEO_QUALITY,
    ),
    (
        ULTRA_HIGH_VIDEO_QUALITY,
        ULTRA_HIGH_VIDEO_QUALITY,
    ),
)

ARGOS_OPERATION_MODE_MOBILE = ArgosMeasuringInstrumentOperationMode.MOBILE.value
ARGOS_OPERATION_MODE_MOBILE_ONLINE = (
    ArgosMeasuringInstrumentOperationMode.MOBILE_ONLINE.value
)
ARGOS_OPERATION_MODE_PERMANENT = ArgosMeasuringInstrumentOperationMode.PERMANENT.value
ARGOS_OPERATION_MODE_NEAR_REAL_TIME = (
    ArgosMeasuringInstrumentOperationMode.NEAR_REAL_TIME.value
)
ARGOS_OPERATION_MODE_MOBILE_LTE_MYTD = (
    ArgosMeasuringInstrumentOperationMode.MOBILE_LTE_MYTD.value
)
ARGOS_OPERATION_MODE_CHOICES = (
    (ARGOS_OPERATION_MODE_MOBILE, "Mobile"),
    (ARGOS_OPERATION_MODE_MOBILE_ONLINE, "Mobile Online (LTE)"),
    (ARGOS_OPERATION_MODE_PERMANENT, "Permanent"),
    (ARGOS_OPERATION_MODE_NEAR_REAL_TIME, "Near-Real Time"),
    (ARGOS_OPERATION_MODE_MOBILE_LTE_MYTD, "Mobile MYTD (LTE)"),
)


def _get_instrument_type_field(**field_kwargs):
    return models.CharField(
        _("Instrument type"),
        max_length=10,
        choices=MEASURING_INSTRUMENT_CHOICES,
        db_index=True,
        **field_kwargs,
    )


def _get_video_quality_field():
    return models.CharField(
        _("Video quality"), max_length=20, choices=VIDEO_QUALITY_CHOICES, null=True
    )


def _get_measurement_field(
    on_delete=models.CASCADE, null=False, related_name="data_sets"
):
    return models.ForeignKey(
        "measuring.Measurement",
        verbose_name=_("Measurement"),
        on_delete=on_delete,
        related_name=related_name,
        null=null,
    )


def measurements_snapshot_directory_path(instance, filename):
    return "measurements/{}/snapshot.jpg".format(instance.uuid)


def measurements_file_directory_path(instance, filename):
    return "measurements/{}/{}".format(instance.uuid, filename)


def argos_configuration_file_directory_path(instance, filename):
    return "instruments/config/argos/{}/{}".format(instance.uuid, filename)


def measurement_data_set_file_directory_path(instance, filename):
    return f"measurements/dataset/{instance.uuid}/{filename}"


def measurement_data_source_file_directory_path(instance, filename):
    return f"measurements/{instance.DATA_SOURCE_TYPE}/{instance.uuid}/{filename}"


def get_failed_measurement_file_path(
    instance, filename
) -> typing.LiteralString | str | bytes:
    return os.path.join(settings.FAILED_FILES_DIR, filename, filename)


class MeasuringInstrument(models.Model):
    """
    Class that represents an instrument for measuring traffic data.
    """

    SERIAL_MAX_LENGTH = 30

    is_being_deleted = models.BooleanField(
        _("Is being deleted?"), editable=False, default=False
    )
    version = models.CharField(_("Version"), max_length=28, blank=True)
    serial = models.CharField(_("Serial"), max_length=SERIAL_MAX_LENGTH, unique=True)
    instrument_type = _get_instrument_type_field()
    owner = models.ForeignKey(
        "organizations.Organization",
        verbose_name=_("Owner"),
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="instruments",
    )
    device_public_key = models.TextField(
        verbose_name=_("Public key of the device"),
        max_length=2048,
        blank=True,
        validators=[RSAPublicKeyValidator()],
    )
    server_public_key = models.TextField(
        verbose_name=_("Public key of the server"),
        max_length=2048,
        blank=True,
        validators=[RSAPublicKeyValidator()],
    )
    server_private_key = encrypt(
        models.TextField(
            verbose_name=_("Private key of the server"),
            max_length=2048,
            blank=True,
            validators=[RSAPrivateKeyValidator()],
        )
    )
    flat_rate_start_date = models.DateTimeField(
        _("Flat Rate Start Date"), null=True, blank=True
    )
    flat_rate_end_date = models.DateTimeField(
        _("Flat Rate End Date"), null=True, blank=True
    )
    postpaid_enabled = models.BooleanField(_("Postpaid Active"), default=False)
    postpaid_rate_per_hour = get_billing_rate_per_hour_field(null=True, blank=True)

    class Meta:
        verbose_name = _("Measuring Instrument")
        verbose_name_plural = _("Measuring Instruments")
        default_related_name = "measuring_instruments"
        ordering = ["serial"]

    def __str__(self):
        return self.serial

    objects = Manager.from_queryset(MeasuringInstrumentQuerySet)()

    @classmethod
    def test_is_flat_rate_active(cls, flat_rate_start_date, flat_rate_end_date):
        return flat_rate_end_date and (
            flat_rate_start_date or make_aware(datetime.datetime.min, pytz.UTC)
        ) <= timezone.now() <= (
            flat_rate_end_date or make_aware(datetime.datetime.max, pytz.UTC)
        )

    @property
    def configurations(self):
        if not self.instrument_type:
            return None
        return getattr(self, f"{self.instrument_type}_configurations")

    @property
    def status(self) -> typing.Optional["ArgosInstrumentStatus"]:
        if not self.instrument_type:
            return None
        return getattr(self, f"{self.instrument_type}_status", None)

    @property
    @admin.display(
        boolean=True,
        description=_("Is provision completed"),
    )
    def is_provision_completed(self):
        return bool(
            self.device_public_key
            and self.server_public_key
            and self.server_private_key
            and getattr(self, "status", None)
        )

    @property
    def not_inside_flatrate_timeframe(self):
        now = timezone.now()
        if self.flat_rate_start_date:
            if self.flat_rate_start_date < now:
                if not self.flat_rate_end_date:
                    return False
                else:
                    return self.flat_rate_end_date < now
            else:
                return True

        return not self.flat_rate_end_date or self.flat_rate_end_date < now

    def decrypt_data(self, b64_data: str, b64_signature: str):
        return decrypt_data_from_device(
            b64_data, b64_signature, self.device_public_key, self.server_private_key
        )

    def create_rms_connection(self):
        if not self.is_provision_completed:
            raise MeasuringInstrumentArgosMissingProvision(self)
        if self.instrument_type != "argos":
            raise MeasuringInstrumentRMSNotArgosDevice(self)
        return self.status.create_rms_connection()

    def deprovision(self):
        if not self.status:
            return
        rms_device_id = (
            getattr(self.status.teltonika_rms_info, "rms_device_id", None)
            if self.status and self.status.teltonika_rms_info
            else None
        )

        ArgosInstrumentStatus.objects.filter(measuring_instrument=self).delete()
        if settings.AWS_IOT_THING_CRUD_ACTIONS_ENABLED:
            IoTClient().remove_thing(self.serial)
        else:
            logger.warning(
                "Did not remove IoT Core thing because setting"
                " `AWS_IOT_THING_CRUD_ACTIONS_ENABLED` is false."
            )

        if rms_device_id and not settings.IGNORE_TELTONIKA_RMS_INFO_DURING_PROVISION:
            TeltonikaClient().unregister_device(device_id=rms_device_id)

    def update_version(self, system_version):
        if not system_version:
            return
        self.version = select_latest_version(system_version, self.version)
        if self.version:
            self.save(update_fields=["version"])

    @property
    def is_flat_rate_active(self):
        return self.test_is_flat_rate_active(
            self.flat_rate_start_date, self.flat_rate_end_date
        )

    def clear_updates(self):
        for update in self.updates.all():
            if update.file:
                if storage_file_exists(default_storage, update.file.name):
                    default_storage.delete(update.file.name)
        self.updates.all().delete()


class ArgosInstrumentStatus(models.Model):
    """
    Class that holds ARGOS specific status information.
    """

    default_gui_username = "argos"
    default_gui_password = "datacollect"
    default_gui_customer_name = "DataCollect TrafficSystems GmbH"
    default_gui_customer_description = "https://www.datacollect.com"
    default_gui_admin_username = DEFAULT_GUI_ADMIN_USERNAME
    default_operation_mode = ARGOS_OPERATION_MODE_MOBILE

    WIFI_SSID_PREFIX = "argos-"

    jetpack_version = models.CharField(
        verbose_name=_("Jetpack software version used on the device"), max_length=100
    )
    jetson_version = models.CharField(
        verbose_name=_("Jetson software version used on the device"), max_length=100
    )
    created_at = models.DateTimeField(
        verbose_name=_("Created at"), auto_now_add=True, editable=False
    )
    wifi_ssid = models.CharField(
        verbose_name=_("WIFI SSID"),
        max_length=len(WIFI_SSID_PREFIX) + MeasuringInstrument.SERIAL_MAX_LENGTH,
    )
    wifi_password = encrypt(
        models.CharField(verbose_name=_("WIFI Password"), max_length=100, null=True)
    )
    external_wifi_ssid = models.CharField(
        null=True,
        verbose_name=_("External WIFI SSID"),
        max_length=32,
        default=None,
    )
    external_wifi_ip_address = models.CharField(
        null=True,
        verbose_name=_("External WIFI IP Address"),
        max_length=45,  # Plan ahead for possible IPv4-mapped IPv6 addresses
        default=None,
    )
    wifi_protocol = models.CharField(
        verbose_name=_("WIFI Protocol"), max_length=10, default="wpa-psk"
    )
    default_gui_admin_password = encrypt(
        models.CharField(
            verbose_name=_("GUI Admin Password"), max_length=100, null=True
        )
    )
    system_user_password = encrypt(
        models.CharField(
            verbose_name=_("System User Password"), max_length=128, null=True
        )
    )
    operation_mode = models.CharField(
        verbose_name=_("Operation Mode"),
        max_length=20,
        choices=ARGOS_OPERATION_MODE_CHOICES,
        default=default_operation_mode,
    )
    teltonika_rms_info: typing.Union[InstrumentTeltonikaRMSInfo, DataClassJsonField] = (
        MeasuringInstrumentTeltonikaRMSInfoField(
            verbose_name=_("Teltonika RMS Information"), null=True, blank=True
        )
    )
    ui_version = models.CharField(
        _("UI Version"),
        max_length=24,
        null=True,
    )
    detector_version = models.CharField(
        _("Detector Version"),
        max_length=24,
        null=True,
    )
    tracking_version = models.CharField(
        _("Tracking Version"),
        max_length=24,
        null=True,
    )
    counting_version = models.CharField(
        _("Counting Version"),
        max_length=24,
        null=True,
    )

    # Relations
    measuring_instrument: typing.Union[
        MeasuringInstrument,
        models.ForeignKey,
    ] = get_measuring_instrument_field(
        related_name="argos_status", on_delete=models.CASCADE
    )

    class Meta:
        verbose_name = _("Argos Instrument Status")
        verbose_name_plural = _("Argos Instrument Status")
        permissions = [
            ("can_provision_argos_instrument", _("Can provision ARGOS instrument"))
        ]

    def __str__(self):
        return "Status for {}".format(self.measuring_instrument)

    @property
    def has_teltonika_rms_support(self):
        if not self.teltonika_rms_info:
            return False
        return bool(self.teltonika_rms_info.rms_device_id)

    @property
    def is_rms_connection_available(self):
        return (
            self.measuring_instrument.is_provision_completed
            and self.measuring_instrument.instrument_type == ARGOS_INSTRUMENT_TYPE
            and self.has_teltonika_rms_support
            and self.teltonika_rms_info.rms_connect_info
            and self.teltonika_rms_info.rms_connect_info.connect_still_valid
        )

    def create_rms_connection(self, is_retry=False):
        # If not a suitable device, stop
        if not self.has_teltonika_rms_support:
            raise MeasuringInstrumentRMSNotSupported(self.measuring_instrument)

        # If already connected, return the connection url from database
        if (
            self.teltonika_rms_info.rms_connect_info
            and self.teltonika_rms_info.rms_connect_info.connect_still_valid
        ):
            return self.teltonika_rms_info.rms_connect_info.connect_url

        teltonika_client = TeltonikaClient()
        if not self.teltonika_rms_info.rms_access_ui_config_id:
            # noinspection PyUnresolvedReferences
            (
                ui_config_id,
                ssh_config_id,
            ) = teltonika_client.setup_rms_access_configuration(
                self.teltonika_rms_info.rms_device_id,
                self.measuring_instrument.serial,
                check_already_exists=True,
            )
            self.teltonika_rms_info.rms_access_ui_config_id = ui_config_id
            self.teltonika_rms_info.rms_access_ssh_config_id = ssh_config_id
            self.save(update_fields=["teltonika_rms_info"])

        # TODO: Remove this once test complete
        try:
            rms_connect_info = (
                teltonika_client.create_connection_to_rms_access_configuration(
                    self.teltonika_rms_info.rms_access_ui_config_id,
                    check_already_exists=True,
                )
            )
        except MeasuringInstrumentTeltonikaOperationError as exc:
            if exc.rms_error_code == "DEVICE_ACCESS_OWNER" and not is_retry:
                self.teltonika_rms_info.rms_access_ui_config_id = None
                self.teltonika_rms_info.rms_access_ssh_config_id = None
                self.save(update_fields=["teltonika_rms_info"])
                return self.create_rms_connection(is_retry=True)
            else:
                raise exc

        self.teltonika_rms_info.rms_connect_info = rms_connect_info
        self.save(update_fields=["teltonika_rms_info"])
        return rms_connect_info.connect_url

    def update_versions(
        self,
        ui_version=None,
        detector_version=None,
        tracking_version=None,
        counting_version=None,
    ):
        update_fields = []
        if ui_version:
            self.ui_version = select_latest_version(self.ui_version, ui_version)
            update_fields.append("ui_version")
        if detector_version:
            self.detector_version = select_latest_version(
                self.detector_version, detector_version
            )
            update_fields.append("detector_version")
        if tracking_version:
            self.tracking_version = select_latest_version(
                self.tracking_version, tracking_version
            )
            update_fields.append("tracking_version")
        if counting_version:
            self.counting_version = select_latest_version(
                self.counting_version, counting_version
            )
            update_fields.append("counting_version")
        self.save(update_fields=update_fields)

    def save(self, *args, **kwargs):
        self.wifi_ssid = f"{self.WIFI_SSID_PREFIX}{self.measuring_instrument.serial}"
        self.wifi_password = get_random_string(length=16)
        self.default_gui_admin_password = get_random_string(length=16)
        super().save(*args, **kwargs)


class ArgosInstrumentConfiguration(models.Model):
    """
    Class that holds ARGOS specific configuration.
    """

    # used for building the file upload paths
    uuid = models.UUIDField(_("UUID"), default=uuid.uuid4)

    file = models.FileField(
        _("Configuration file"),
        upload_to=argos_configuration_file_directory_path,
        max_length=255,
        editable=False,
    )
    creator = models.ForeignKey(
        "accounts.User",
        verbose_name=_("Creator"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_argos_configurations",
        editable=False,
    )
    creator_organization = models.ForeignKey(
        "organizations.Organization",
        verbose_name=_("Owner"),
        on_delete=models.CASCADE,
        blank=True,
        null=True,
        default=None,
    )
    gui_username = models.CharField(
        verbose_name=_("GUI Username"),
        max_length=100,
    )
    gui_password = models.CharField(
        verbose_name=_("GUI Password"),
        max_length=100,
    )
    gui_admin_username = models.CharField(
        verbose_name=_("GUI Admin Username"),
        max_length=100,
        default=DEFAULT_GUI_ADMIN_USERNAME,
    )
    gui_admin_password = models.CharField(
        verbose_name=_("GUI Admin Password"), max_length=100, null=True, default=None
    )
    gui_customer_name = models.CharField(
        verbose_name=_("GUI Customer name"),
        max_length=100,
    )
    gui_customer_description = models.CharField(
        verbose_name=_("GUI Customer description"),
        max_length=250,
        blank=True,
    )
    debug_mode = models.BooleanField(verbose_name=_("Debug mode"), default=False)
    record_video = models.BooleanField(verbose_name=_("Record video"), default=False)
    video_quality = _get_video_quality_field()
    distance_measurement = models.BooleanField(
        verbose_name=_("Distance measurement"), default=False
    )
    battery_type = models.PositiveSmallIntegerField(
        verbose_name=_("Battery type"), default=3
    )
    battery_ta_hours = models.PositiveSmallIntegerField(
        verbose_name=_("Battery ta hours"), default=24
    )
    battery_standby_hours = models.PositiveSmallIntegerField(
        verbose_name=_("Battery standby hours"), default=72
    )
    battery_count = models.PositiveSmallIntegerField(
        verbose_name=_("Battery count"), default=1
    )
    created_at = models.DateTimeField(
        verbose_name=_("Created at"), auto_now_add=True, editable=False
    )
    # Relations
    measuring_instrument = get_measuring_instrument_field(
        related_name="argos_configurations", many=True, on_delete=models.CASCADE
    )

    class Meta:
        verbose_name = _("Argos Instrument Configuration")
        verbose_name_plural = _("Argos Instrument Configurations")
        get_latest_by = "created_at"
        ordering = ["-created_at"]

    def __str__(self):
        return "Configuration for {}".format(self.measuring_instrument)

    @property
    def default_gui_admin_password(self):
        """Return the default GUI Admin Password from ArgosInstrumentStatus"""
        return ArgosInstrumentStatus.objects.get(
            measuring_instrument__pk=self.measuring_instrument.pk
        ).default_gui_admin_password

    def to_dict(self):
        return dict(
            username=self.gui_username,
            password=self.gui_password,
            superAdminUsername=self.gui_admin_username,
            superAdminPassword=self.gui_admin_password,
            customer_name=self.gui_customer_name,
            customer_information=self.gui_customer_description,
            debug_mode=self.debug_mode,
            record_video=self.record_video,
            video_quality=self.video_quality,
            distance_measurement=self.distance_measurement,
            battery_type=self.battery_type,
            battery_ta_hours=self.battery_ta_hours,
            battery_standby_hours=self.battery_standby_hours,
            battery_count=self.battery_count,
            serial=self.measuring_instrument.serial,
        )

    def to_json(self, unencrypted=False):
        content = json.dumps(self.to_dict())
        if unencrypted:
            return content

        return json.dumps(
            ArgosConfigFileEncrypt.encrypt_content(
                content,
                server_private_key=self.measuring_instrument.server_private_key,
                device_public_key=self.measuring_instrument.device_public_key,
            )
        )

    def save(self, *args, **kwargs):
        if self._state.adding:
            # Check if provisioned before any further process
            if not self.measuring_instrument.is_provision_completed:
                raise MeasuringInstrumentArgosMissingProvision(
                    self.measuring_instrument
                )

            if (
                self.measuring_instrument.status.operation_mode
                == ARGOS_OPERATION_MODE_PERMANENT
            ):
                raise MeasuringInstrumentConfigurationNotSupported(
                    self.measuring_instrument
                )

            # Determine admin password
            if not self.gui_admin_password:
                self.gui_admin_password = self.default_gui_admin_password

            f_name = f"config_{timezone.now()}.argos"
            self.file.save(
                f_name,
                ContentFile(self.to_json().encode("utf-8"), f_name),
                save=False,
            )

            # Determine creator organization
            self.creator_organization = (
                self.creator.organization if self.creator else None
            )
        return super().save(*args, **kwargs)


class MeasurementDataSet(models.Model):
    data_model = None
    error_messages = {
        "start_greater_than_end": _("Start can not be greater than end."),
    }

    uuid = models.UUIDField(_("UUID"), default=uuid.uuid4)
    measuring_instrument = models.ForeignKey(
        "measuring.MeasuringInstrument",
        on_delete=models.SET_NULL,
        related_name="data_sets",
        null=True,
    )
    measurement: Measurement = _get_measurement_field()
    data_start = models.DateTimeField(_("Data start"), null=True)
    data_end = models.DateTimeField(_("Data end"), null=True)
    data_is_speed_measured = models.BooleanField(
        _("Is speed measured?"),
        default=False,
        help_text=_("Indicates if the measurement data contains speed information."),
    )
    data_count = models.IntegerField(_("Data count"), editable=False, default=0)
    DATA_STATUS_VALID = 0
    DATA_STATUS_STALE = 1
    DATA_STATUS_IN_PROGRESS = 2
    DATA_STATUS_CHOICES = (
        (DATA_STATUS_VALID, _("Valid")),
        (DATA_STATUS_STALE, _("Stale")),
        (DATA_STATUS_IN_PROGRESS, _("In progress")),
    )
    data_status = models.SmallIntegerField(
        _("Data status"),
        choices=DATA_STATUS_CHOICES,
        default=DATA_STATUS_STALE,
        editable=False,
    )

    class Meta:
        verbose_name = _("Measurement data set")
        verbose_name_plural = _("Measurement data sets")
        ordering = ["measuring_instrument__serial"]
        get_latest_by = "data_end"
        constraints = [
            UniqueConstraint(
                fields=["measuring_instrument", "measurement"],
                name="unique_measuring_instrument_measurement",
            )
        ]

    @property
    def data_is_stale(self):
        return self.data_status == self.DATA_STATUS_STALE

    def calculate_quota_hours(self):
        if self.data_start is None or self.data_end is None:
            return 0

        total_hours, remaining_minutes = divmod(
            calculate_difference_in_hours(self.data_end, self.data_start) * 60, 60
        )

        if remaining_minutes > 10:
            total_hours += 1

        return total_hours

    def test_start_greater_than_end(self):
        return self.data_start and self.data_end and self.data_start > self.data_end

    def clean(self):
        super().clean()
        if self.test_start_greater_than_end():
            raise ValidationError(self.error_messages["start_greater_than_end"])

    def invalidate_data(self):
        self.data_status = self.DATA_STATUS_STALE
        self.save(update_fields=["data_status"])

    def duplicate(self, *args, **kwargs):
        new_data_set = deepcopy(self)
        new_data_set.id = None
        if "measurement" in kwargs:
            new_data_set.measurement = kwargs["measurement"]
        new_data_set.uuid = uuid.uuid4()
        new_data_set.save()

        return new_data_set

    @property
    def data(self):
        """
        :rtype:
        django.db.models.query.QuerySet[measuring.data.models.ArgosMeasurementObject]
        """
        # join data on concrete `MeasurementDataSet` relation
        # noinspection PyUnresolvedReferences
        return self.measurement.data_model.objects.filter(data_set=self)


class ArgosDataSourceABCModel(models.Model, metaclass=ABCModelBase):
    @abstractmethod
    def load_raw_data_records(self, port_lines=None, polygons=None, **kwargs):
        pass

    @abstractmethod
    def parse_and_import_tracks(self, force=False):
        """
        Read source files and get raw tracks info out of them.
        :param force: Purge previously present tracks and run the function
        instead of ignoring if tracks were already present
        """
        pass

    class Meta:
        abstract = True


def get_re_counting_fields_ttl():
    return datetime.timedelta(days=settings.RECOUNTING_FILES_RETENTION_DAYS)


class ArgosMeasurementUpload(ArgosDataSourceABCModel):
    DATA_SOURCE_TYPE = "upload"
    FILE_FIELDS = [
        "tracking_results_file",
        "counting_results_file",
        "configuration_file",
        "argos_file",
    ]

    uuid = models.UUIDField(_("UUID"), default=uuid.uuid4)
    data_set = models.OneToOneField(
        "measuring.ArgosMeasurementDataSet",
        verbose_name=_("Data set"),
        on_delete=models.CASCADE,
        # DATA_SOURCE_TYPE. Putting "upload" for better discoverability
        related_name="upload",
    )
    creator = models.ForeignKey(
        "accounts.User",
        verbose_name=_("Creator"),
        on_delete=models.SET_NULL,
        related_name="argos_uploads",
        editable=False,
        null=True,
    )
    uploaded_at = models.DateTimeField(
        _("Uploaded at"), auto_now_add=True, editable=False
    )
    measuring_instrument = models.ForeignKey(
        "measuring.MeasuringInstrument",
        on_delete=models.PROTECT,
        related_name="argos_uploads",
        db_index=False,
        null=True,
    )
    measurement_time = models.DateTimeField(
        _("Measurement time"), editable=False, null=True
    )
    name = models.CharField(_("Name"), blank=True, max_length=100)
    argos_file: ExpiryFileFieldFile = ExpiryFileField(
        _("ARGOS file"),
        help_text=_("ARGOS file."),
        upload_to=measurement_data_source_file_directory_path,
        max_length=255,
        editable=False,
        ttl=get_re_counting_fields_ttl,
    )
    tracking_results_file: ExpiryFileFieldFile = ExpiryFileField(
        _("Tracking results file"),
        help_text=_("Tracking file generated by the ARGOS device."),
        upload_to=measurement_data_source_file_directory_path,
        max_length=255,
        editable=False,
        ttl=get_re_counting_fields_ttl,
    )
    counting_results_file = models.FileField(
        _("Counting file"),
        help_text=_("Result of the MOT based counting."),
        upload_to=measurement_data_source_file_directory_path,
        max_length=255,
        blank=True,
    )
    counting_results_dir = models.TextField(
        null=True, default=None, verbose_name=_("S3 directory containing file blocks")
    )
    configuration_file = models.FileField(
        _("Configuration file"),
        upload_to=measurement_data_source_file_directory_path,
        max_length=255,
    )
    zip_password = models.CharField(
        _("Zip password"),
        max_length=180,
    )
    ui_version = models.CharField(
        _("UI Version"),
        max_length=24,
        null=True,
    )
    detector_version = models.CharField(
        _("Detector Version"),
        max_length=24,
        null=True,
    )
    tracking_version = models.CharField(
        _("Tracking Version"),
        max_length=24,
        null=True,
    )
    counting_version_on_upload = models.CharField(
        _("Counting Version On Upload"),
        max_length=24,
        null=True,
    )
    counting_version = models.CharField(
        _("Counting Version"),
        max_length=24,
        null=True,
    )
    configuration_parsed = ArgosTrackCountingConfigField(_("Counting configuration"))

    class Meta:
        verbose_name = _("Measurement ARGOS upload")
        verbose_name_plural = _("Measurement ARGOS uploads")
        default_related_name = "argos_uploads"
        ordering = ["uploaded_at"]
        get_latest_by = "uploaded_at"
        constraints = [
            UniqueConstraint(
                fields=["measuring_instrument", "measurement_time"],
                name="unique_measuring_instrument_measurement_time",
            )
        ]

    def __str__(self):
        if self.name and self.uploaded_at:
            return f"{self.name} ({self.uploaded_at})"
        return super().__str__()

    @property
    def is_rdp(self):
        return os.path.splitext(self.tracking_results_file.name)[1] == ".bin"

    @property
    def can_be_recounted(self) -> bool:
        return (
            self.tracking_results_file.name
            and timezone.now()
            <= self.uploaded_at
            + datetime.timedelta(days=settings.RECOUNTING_COOLDOWN_DAYS)
        )

    def generate_modified_rdp_tracking_results_file(
        self,
    ) -> typing.Generator[bytes, None, None]:
        modifier = ArgosRdpConfigurationFileModifier
        with self.tracking_results_file.open("rb") as tracking_results_f:
            yield from modifier.change_counting_lines_generator(
                tracking_results_f,
                self.data_set.port_lines or [],
                self.data_set.polygons or [],
                self.data_set.distances or [],
            )

    def generate_modified_config_file(self) -> typing.Generator[bytes, None, None]:
        modifier = ArgosXmlConfigurationFileModifier
        with self.configuration_file.open("rb") as configuration_f:
            new_xml_string = modifier.change_counting_lines(
                configuration_f,
                self.data_set.port_lines or [],
                self.data_set.polygons or [],
                self.data_set.distances or [],
            )
        yield new_xml_string.encode("utf-8")

    # noinspection PyUnusedLocal
    def duplicate(self, *args, **kwargs):
        new_upload = deepcopy(self)
        new_upload.id = None
        if "data_set" in kwargs:
            new_upload.data_set = kwargs["data_set"]
        new_upload.measuring_instrument = None
        new_upload.uuid = uuid.uuid4()

        upload_files = {}
        for file_field in self.FILE_FIELDS:
            upload_files[file_field] = str(getattr(self, file_field))

        for field_name, file_path in upload_files.items():
            if not file_path:
                continue

            file_name = os.path.basename(file_path)
            setattr(
                new_upload,
                field_name,
                measurement_data_source_file_directory_path(new_upload, file_name),
            )

            default_storage.copy(
                file_path,
                measurement_data_source_file_directory_path(new_upload, file_name),
            )

        new_upload.save()

        return new_upload

    def load_raw_data_records(
        self,
        port_lines=None,
        polygons=None,
        distances=None,
        force_counting=False,
        counting_status_cb: typing.Callable[[CountingStatus], None] = None,
        force_old_counting: bool = False,
        detect_pedestrian_intermediate_stations: bool = False,
    ):
        polygons = polygons or {}
        counting_has_run = False

        if port_lines or polygons:
            configuration_changed = port_lines != (
                self.configuration_parsed.lines or []
            ) or (
                polygons and polygons != (self.configuration_parsed.pd_polygons or [])
            )
            if (
                not self.counting_results_file
                or force_counting
                or configuration_changed
            ):
                self.run_counting(
                    port_lines=port_lines,
                    polygons=polygons,
                    distances=distances,
                    counting_status_cb=counting_status_cb,
                    force_old_counting=force_old_counting,
                    data_source=self,
                    detect_pedestrian_intermediate_stations=detect_pedestrian_intermediate_stations,
                )
                counting_has_run = True

        if not self.counting_results_file:
            return []

        # Check if we have an empty file
        counting_data_gen, counting_data_gen_test_empty = itertools.tee(
            self.parse_counting_data()
        )
        try:
            next(counting_data_gen_test_empty)
        except EmptyCountingFileException:
            if force_counting or counting_has_run:
                return []
            return self.load_raw_data_records(
                port_lines=port_lines,
                polygons=polygons,
                distances=distances,
                force_old_counting=force_old_counting,
                force_counting=True,
                counting_status_cb=counting_status_cb,
                detect_pedestrian_intermediate_stations=detect_pedestrian_intermediate_stations,
            )
        except StopIteration:
            pass
        return counting_data_gen

    def _parse_tracking_results(
        self,
        port_lines,
        polygons,
        distances,
        counting_status_cb: typing.Callable[[CountingStatus], None] = None,
        force_old_counting: bool = False,
    ):
        counting_config: ArgosTrackCountingConfig = copy.deepcopy(
            self.configuration_parsed
        )
        counting_config.update_from_mytd(port_lines, polygons, distances)
        try:
            with self.tracking_results_file.open("rb") as tracking_results_f:
                yield from ArgosTrackingResultProcessor.count_tracks(
                    f_tracking_results=tracking_results_f,
                    counting_config=counting_config,
                    counting_status_cb=counting_status_cb,
                    force_old_counting=force_old_counting,
                    publish_incomplete_tracks=settings.TRACK_COUNTING_PUBLISH_INCOMPLETE_TRACKS,
                )
        except IOError as exc:
            raise ArgosMeasurementUploadBrokenMotFileException(self) from exc
        except TrackCountingException as exc:
            raise ArgosMeasurementUploadTrackCountingFailed(self) from exc

    def _parse_intermediate_stations_for_pedestrian(
        self: ArgosMeasurementUpload,
        polygons: typing.List[ArgosPolygon],
        track: PedestrianKeyPointsTrack,
    ):
        sorted_frame_keys = track.get_sorted_frames()
        stations = []
        for frame_key in sorted_frame_keys:
            detection: DetectedObject = track.frames_detections[frame_key]
            for polygon in polygons:
                if (
                    not stations or stations[-1] != polygon.name
                ) and polygon.track_counting_polygon.contains(detection.point):
                    stations.append(polygon.name)

        if not stations:
            return []

        # In some cases, our results differ from that in track_counting
        # For now, we will keep our first point if it does not match the track's
        # enter point... Same with exit. Worth investigating the procedure of
        # track_counting so both counting logics are consistent
        origin = track.get_enter_port_name().strip('"')
        destination = track.get_exit_port_name().strip('"')
        if len(stations) == 1 and stations[0] in [origin, destination]:
            return []

        # One more solution to this would be that we find the latest origin in
        # intermediate stations and use that
        # Example, for P1->P2 with intermediate stations: P1,P3,P5,P1,P4,P5,P2,P1,P3
        #   We use P3.
        # But something like this will have it's own edge cases so it should be handled
        # as a separate task
        if stations[0] == origin:
            stations.pop(0)
        if stations[-1] == destination:
            stations.pop(-1)

        return stations

    def run_counting(
        self,
        port_lines: list[ArgosPortLine],
        polygons: list[ArgosPolygon] = None,
        distances=None,
        counting_status_cb: typing.Callable[[CountingStatus], None] = None,
        force_old_counting: bool = False,
        data_source: typing.Optional[ArgosMeasurementUpload, None] = None,
        detect_pedestrian_intermediate_stations: bool = False,
    ):
        polygons = polygons or []

        tracks = self._parse_tracking_results(
            port_lines,
            polygons,
            distances,
            counting_status_cb=counting_status_cb,
            force_old_counting=force_old_counting,
        )

        track_rows = []
        for track in tracks:
            # If pedestrian track, count intermediate stations
            intermediate_stations_str = ""
            if detect_pedestrian_intermediate_stations and isinstance(
                track, PedestrianKeyPointsTrack
            ):
                intermediate_stations = (
                    self._parse_intermediate_stations_for_pedestrian(polygons, track)
                )
                if intermediate_stations:
                    intermediate_stations_str = '"{}"'.format(
                        "|".join(intermediate_stations)
                    )
            track_rows.append(
                "{},{}".format(str(track.get_count_info()), intermediate_stations_str)
            )

        counting_results_file = ContentFile(
            "\n".join(track_rows).encode("utf-8"), ArgosMeasurementFile.DATA_FILE_NAME
        )
        self.counting_results_file.save(
            ArgosMeasurementFile.DATA_FILE_NAME, counting_results_file, save=True
        )

        # Update latest counting version
        if data_source and hasattr(data_source, "counting_version"):
            data_source.counting_version = f"v{COUNTING_VERSION}"
            data_source.save(update_fields=["counting_version"])

    def parse_counting_data(self):
        try:
            # Ensure the internal file object is not already cached and opened
            # in text mode instead of binary mode.
            del self.counting_results_file.file
            # S3 files are always opened in binary mode and decoded internally
            # when mode is set to text mode during open (.open="r"). This raises
            # UnicodeDecodeError because it uses chunk reading and in rare cases the
            # chunk ends between two unicode characters. That's why we open the file
            # in binary mode and use the io.TextIOWrapper for handling the decoding.
            with self.counting_results_file.open("rb") as counting_results_f_b:
                if not counting_results_f_b.read(1):
                    raise EmptyCountingFileException(
                        "Counting file does not contain any data."
                    )
                counting_results_f_b.seek(0)
                with TextIOWrapper(
                    counting_results_f_b, encoding="utf-8"
                ) as counting_results_f:
                    yield from ArgosDataFileParser.parse(
                        f_data=counting_results_f,
                        start=self.measurement_time,
                    )
        except IOError as exc:
            raise ArgosMeasurementUploadBrokenCountingFileException(self, exc)

    def to_measurement_file(self, measurement_f):
        for chunk in self.generate_measurement_file():
            measurement_f.write(chunk)

    def generate_measurement_file(self):
        tracking_results_f = None
        try:
            snapshot_f = self.data_set.snapshot.open("rb")
            snapshot_f_gen = fp_to_iterable(snapshot_f)
            # Use modified versions of the files instead of the original ones.
            # The original file should be stored during import (see MYTD2-663)
            # tracking_results_f = self.tracking_results_file.open("rb")
            # configuration_f = self.configuration_file.open("rb")

            configuration_f_gen = self.generate_modified_config_file()

            if self.is_rdp:
                tracking_results_f_gen = (
                    self.generate_modified_rdp_tracking_results_file()
                )
            else:
                configuration_f_gen, configuration_f_gen_for_mot_to_rdp = itertools.tee(
                    configuration_f_gen
                )
                snapshot_f_gen, snapshot_f_gen_for_mot_to_rdp = itertools.tee(
                    snapshot_f_gen
                )
                tracking_results_f = self.tracking_results_file.open("rb")
                tracking_results_f_gen = (
                    RDPTrackCountingFileWriter().generate_rdp_from_mot(
                        mot_file=tracking_results_f,
                        config_f=iterable_to_stream(configuration_f_gen_for_mot_to_rdp),
                        image_f=iterable_to_stream(snapshot_f_gen_for_mot_to_rdp),
                        data_start=self.data_set.data_start,
                        data_end=self.data_set.data_end,
                    )
                )

        except IOError as exc:
            raise MeasurementUploadBrokenFileException(self) from exc

        try:
            counting_results_f = self.counting_results_file.open("rb")
        except IOError:
            counting_results_f = None

        # noinspection PyArgumentList
        yield from ArgosMeasurementFile.generate_file(
            envelope=ArgosEnvelope(
                time=self.measurement_time,
                end_time=self.data_set.data_end,
                ui_version=self.ui_version,
                detector_version=self.detector_version,
                tracking_version=self.tracking_version,
                counting_version=self.counting_version,
                location=self.name,
                serial=self.measuring_instrument.serial,
                key="strong_zip_password",
            ),
            snapshot_f_gen=snapshot_f_gen,
            configuration_f_gen=configuration_f_gen,
            tracking_results_f_gen=tracking_results_f_gen,
            counting_results_f_gen=(
                fp_to_iterable(counting_results_f) if counting_results_f else None
            ),
            is_rdp=self.is_rdp,
        )

        snapshot_f.close()
        if tracking_results_f:
            tracking_results_f.close()
        if counting_results_f:
            counting_results_f.close()

    def parse_and_import_tracks(self, force=False):
        try:
            active_tracks = ActiveTracks()
            argos_tracking_data_objects = []
            with self.tracking_results_file.open("rb") as tracking_results_f:
                src_file_processor = process_src_file(tracking_results_f, active_tracks)

                # Proto event sequence starts with 1
                current_event_sequence = 0
                # Tracks start with zero
                current_track_id = -1

                message_to_dict_kwargs = {
                    "including_default_value_fields": True,
                    "preserving_proto_field_name": True,
                    "descriptor_pool": events_pb2.DESCRIPTOR,
                }
                for _proto_event in src_file_processor:
                    proto_event: AnalysisEventsType = _proto_event
                    current_event_sequence += 1
                    if not isinstance(proto_event, events_pb2.AnalysisDataEvent):
                        continue

                    for track in proto_event.tracks:
                        current_track_id += 1
                        track_dict: dict = MessageToDict(
                            track, **message_to_dict_kwargs
                        )
                        # noinspection PyArgumentList
                        analysis_track = ArgosAnalysisTrack(**track_dict)

                        start_timestamp = (
                            analysis_track.first_point.timestamp_as_datetime
                        )
                        if start_timestamp and start_timestamp.year < 2000:
                            start_timestamp = (
                                self.data_set.data_start
                                + datetime.timedelta(
                                    seconds=start_timestamp.timestamp()
                                )
                            )

                        end_timestamp = analysis_track.last_point.timestamp_as_datetime
                        if end_timestamp and end_timestamp.year < 2000:
                            end_timestamp = (
                                self.data_set.data_start
                                + datetime.timedelta(seconds=end_timestamp.timestamp())
                            )

                        vehicle_class = analysis_track.get_vehicle_class(
                            self.configuration_parsed.country or COUNTRY_CODE_GERMANY
                        )

                        if vehicle_class:
                            argos_tracking_data_objects.append(
                                ArgosAnalysisTrackObject(
                                    data_set=self.data_set,
                                    track_id=current_track_id,
                                    event_sequence=current_event_sequence,
                                    start_timestamp=start_timestamp,
                                    end_timestamp=end_timestamp,
                                    vehicle_class=vehicle_class,
                                    track_data=analysis_track,
                                )
                            )
        except IOError as exc:
            raise ArgosMeasurementUploadBrokenMotFileException(self) from exc
        except TrackCountingException as exc:
            raise ArgosMeasurementUploadTrackCountingFailed(self) from exc

        # Mend timestamps that start from zero :facepalm:
        argos_tracking_data_objects = [
            argos_tracking_data_object
            for argos_tracking_data_object in argos_tracking_data_objects
        ]
        ArgosAnalysisTrackObject.objects.bulk_create(
            argos_tracking_data_objects, batch_size=5000, ignore_conflicts=True
        )


class ArgosMeasurementCountingResultsFile(ArgosDataSourceABCModel):
    DATA_SOURCE_TYPE = "results_file"

    uuid = models.UUIDField(_("UUID"), default=uuid.uuid4)
    data_set = models.OneToOneField(
        "measuring.ArgosMeasurementDataSet",
        verbose_name=_("Data set"),
        on_delete=models.CASCADE,
        related_name=DATA_SOURCE_TYPE,
    )
    measurement_time = models.DateTimeField(_("Measurement time"), editable=False)
    counting_results_file = models.FileField(
        _("Counting file"),
        help_text=_("Result of the MOT based counting."),
        upload_to=measurement_data_source_file_directory_path,
        max_length=255,
    )

    def load_raw_data_records(self, port_lines=None, polygons=None, **kwargs):
        try:
            with self.counting_results_file.open("r") as counting_results_f:
                yield from ArgosDataFileParser.parse(
                    f_data=counting_results_f,
                    start=self.measurement_time,
                )
        except IOError as exc:
            raise ArgosMeasurementUploadBrokenCountingFileException(self) from exc

    def parse_and_import_tracks(self, force=False):
        pass

    class Meta:
        verbose_name = _("Measurement ARGOS counting results file")
        verbose_name_plural = _("Measurement ARGOS counting results files")
        ordering = ["measurement_time"]
        get_latest_by = "measurement_time"


class ArgosMeasurementStream(MeasurementDataSet):
    DATA_SOURCE_TYPE = "stream"

    class Meta:
        abstract = True


class ArgosMeasurementDataSet(MeasurementDataSet):
    MAX_PORT_LINES = 16
    MAX_DISTANCES = sum(range(MAX_PORT_LINES))
    MAX_OD_FILTERS = 16  # Possible would be MAX_PORT_LINES ** 2.
    MAX_SPEED = defaultdict(
        lambda: 300,
        {
            MeasuringObjectVehicleClass.BICYCLE: 50,
            MeasuringObjectVehicleClass.PEDESTRIAN: 15,
            MeasuringObjectVehicleClass.BUS: 90,
            MeasuringObjectVehicleClass.LIGHT_TRUCK: 100,
            MeasuringObjectVehicleClass.SINGLE_UNIT_TRUCK: 100,
            MeasuringObjectVehicleClass.COMBINATION_UNIT_TRUCK: 90,
            MeasuringObjectVehicleClass.TRUCK: 90,
            MeasuringObjectVehicleClass.SEMI_TRAILER_TRUCK: 90,
            MeasuringObjectVehicleClass.TRUCK_W_TRAILER: 90,
        },
    )

    base_ptr = models.OneToOneField(
        MeasurementDataSet,
        on_delete=models.CASCADE,
        parent_link=True,
        primary_key=True,
        related_name="argos",
    )
    argos_measurement: ArgosMeasurement = models.ForeignKey(
        "measuring.ArgosMeasurement",
        verbose_name=_("Argos measurement"),
        on_delete=models.CASCADE,
        related_name="argos_data_sets",
    )
    DATA_SOURCE_TYPE_SYSTEM = "system"
    DATA_SOURCE_TYPE_CHOICES = (
        (
            ArgosMeasurementUpload.DATA_SOURCE_TYPE,
            _("Upload"),
        ),
        (
            ArgosMeasurementStream.DATA_SOURCE_TYPE,
            _("Stream"),
        ),
        (
            ArgosMeasurementCountingResultsFile.DATA_SOURCE_TYPE,
            _("Counting results file"),
        ),
        (
            DATA_SOURCE_TYPE_SYSTEM,
            _("System generated"),
        ),
    )
    data_source_type = models.CharField(
        _("Data source type"),
        max_length=16,
        choices=DATA_SOURCE_TYPE_CHOICES,
        default=DATA_SOURCE_TYPE_SYSTEM,
    )
    directions = ArrayField(
        MeasuringObjectDirectionsField(),
        size=len(MeasuringObjectMultiDirection),
        verbose_name=_("Directions"),
        validators=[UniqueValuesValidator()],
        null=True,
    )
    directions_pedestrians_cls = ArrayField(
        MeasuringObjectDirectionsField(),
        size=len(MeasuringObjectMultiDirection),
        verbose_name=_("Pedestrian Directions"),
        validators=[UniqueValuesValidator()],
        null=True,
    )
    port_lines = ArrayField(
        ArgosPortLineField(),
        size=MAX_PORT_LINES,
        verbose_name=_("Port lines"),
        validators=[ArrayMinLengthValidator(2)],
        # random generated data sets do not have port lines
        null=True,
    )

    polygons = ArrayField(
        ArgosPolygonField(),
        verbose_name=_("Polygons"),
        null=True,
        blank=True,
        default=None,
    )
    distances = ArrayField(
        ArgosDistanceField(),
        size=MAX_DISTANCES,
        verbose_name=_("Distances"),
        null=True,
        blank=True,
    )
    od_filters = ArrayField(
        ArgosODFilterField(),
        size=MAX_OD_FILTERS,
        verbose_name=_("Origin destination filter"),
        validators=[UniqueValuesValidator()],
        null=True,
        blank=True,
    )
    snapshot = models.ImageField(
        _("Snapshot file"),
        upload_to=measurement_data_set_file_directory_path,
        max_length=255,
        width_field="snapshot_width",
        height_field="snapshot_height",
        # random generated data sets do not have a snapshot
        null=True,
    )
    snapshot_width = models.PositiveSmallIntegerField(
        _("Snapshot width"), editable=False, null=True
    )
    snapshot_height = models.PositiveSmallIntegerField(
        _("Snapshot height"), editable=False, null=True
    )
    DIRECTIONS_INVALIDATE = 0
    DIRECTIONS_RECALCULATE = 1
    DIRECTIONS_DO_NOTHING = 2
    DIRECTIONS_ON_PORT_LINES_CHANGE_CHOICES = (
        (DIRECTIONS_INVALIDATE, _("Invalidate.")),
        (DIRECTIONS_RECALCULATE, _("Recalculate based on port lines.")),
        (DIRECTIONS_DO_NOTHING, _("Do nothing and keep the current value.")),
    )
    directions_on_port_lines_change = models.PositiveSmallIntegerField(
        _("Directions strategy on port line change."),
        help_text=_(
            "Determine what happens with the directions when the port lines change."
        ),
        choices=DIRECTIONS_ON_PORT_LINES_CHANGE_CHOICES,
        default=DIRECTIONS_RECALCULATE,
    )
    directions_valid = models.BooleanField(
        _("Directions valid?"), editable=False, default=True
    )
    instrument_config_pitch_angle = models.FloatField(
        _("Camera Pitch Angle"), null=True, default=DEFAULT_CAMERA_PITCH_ANGLE
    )
    # We may not need this field anyway
    is_streamed = models.BooleanField(default=False)
    is_endless = models.BooleanField(default=False)

    class Meta:
        verbose_name = _("ARGOS measurement data set")
        verbose_name_plural = _("ARGOS measurement data sets")
        default_related_name = "argos_data_sets"

    objects = ArgosMeasurementDataSetManager()

    def __init__(self, *args, **kwargs):
        super(ArgosMeasurementDataSet, self).__init__(*args, **kwargs)

    def __str__(self):
        if self.measurement:
            streamed_suffix = " (Streamed)" if self.is_streamed else ""
            endless_suffix = " (Endless)" if self.is_endless else ""
            return f"{self.measurement} ARGOS data set{streamed_suffix}{endless_suffix}"
        return super().__str__()

    def save(self, *args, **kwargs):
        if self.argos_measurement_id:
            self.measurement_id = self.argos_measurement_id
        return super().save(*args, **kwargs)

    def duplicate(self, *args, **kwargs):
        new_argos_data_set = deepcopy(self)
        new_argos_data_set.id = None
        if "data_set" in kwargs:
            new_argos_data_set.base_ptr = kwargs["data_set"]
        if "argos_measurement" in kwargs:
            new_argos_data_set.argos_measurement = kwargs["argos_measurement"]
        new_argos_data_set.save()

        return new_argos_data_set

    @classmethod
    def get_speed(cls, distance_map, origin, origin_ts, destination, destination_ts):
        distance_in_m = distance_map.get(
            frozenset(
                (
                    origin,
                    destination,
                )
            ),
            None,
        )
        if distance_in_m is None:
            return None

        time_diff = (destination_ts - origin_ts).total_seconds() / 3600.0
        if not time_diff:
            return None

        speed = round((distance_in_m / 1000.0) / time_diff)
        return speed

    @property
    def data_model(self):
        return apps.get_model(
            "data",
            (
                "ArgosMeasurementObject"
                if self.is_endless or self.is_streamed
                else "AggDataForTerminatedUploads"
            ),
        )

    @property
    def data_source(
        self,
    ) -> typing.Union[
        ArgosMeasurementUpload,
        ArgosMeasurementStream,
        ArgosMeasurementCountingResultsFile,
    ]:
        return getattr(self, self.data_source_type)

    @property
    def can_be_recounted(self):
        # Only upload-based dataset can be recounted. If soft ttl has passed,
        # then upload-based datasets also can't be recounted
        # DATA_SOURCE_TYPE_SYSTEM is mainly seen in testing...?
        # TODO: Clean way would be to adjust the tests to have a proper upload so we
        #  can avoid openings in testing that may cause confusions in production
        return self.data_source_type == self.DATA_SOURCE_TYPE_SYSTEM or (
            self.data_source_type == ArgosMeasurementUpload.DATA_SOURCE_TYPE
            and self.upload.can_be_recounted
        )

    @property
    def enabled_port_lines(self):
        if self.port_lines is None:
            return None
        # noinspection PyTypeChecker
        return [port_line for port_line in self.port_lines if not port_line.disabled]

    @property
    def is_counting_complete(self) -> bool:
        # Scheduled measurements can be deleted 1 day after their data end.
        # Live measurements can be deleted 1 day after their last message.
        if not self.data_end:
            return False

        if (
            not self.is_streamed
            or (
                self.is_endless
                and timezone.now()
                > self.data_end + settings.LIVE_MEASUREMENT_DELTA_FOR_COMPLETION
            )
            or (
                not self.is_endless
                and timezone.now()
                > self.data_end + settings.SCHEDULED_MEASUREMENT_DELTA_FOR_COMPLETION
            )
        ):
            return True

        return False

    @property
    def is_streamed_counting_terminated(self):
        if not self.is_streamed:
            raise TypeError(
                "Non-streamed measurements cannot be terminated. "
                "Did you mean to call this function for a streamed measurement?"
            )
        # If is live, then it is considered terminated if counting is complete
        if self.is_endless and self.is_counting_complete:
            return True
        # If is scheduled, then it is considered terminated if raw rdp file exists
        # for it
        if (
            not self.is_endless
            and hasattr(self, "upload")
            and self.upload.tracking_results_file.name
        ):
            return True
        return False

    @property
    def port_lines_name_to_id_map(self) -> dict[str, int]:
        return {
            port_line.name: i + 1
            for i, port_line in enumerate(self.enabled_port_lines or {})
        }

    @property
    def port_lines_id_to_name_map(self) -> dict[int, str]:
        return {
            i + 1: port_line.name
            for i, port_line in enumerate(self.enabled_port_lines or {})
        }

    @property
    def pedestrian_name_to_id_map(self) -> dict[str, int]:
        return {polygon.name: i + 1 for i, polygon in enumerate(self.polygons or [])}

    @property
    def pedestrian_polygons_id_to_name_map(self) -> dict[int, str]:
        return {i + 1: polygon.name for i, polygon in enumerate(self.polygons or [])}

    def get_data_end_forcefully(self):
        """To handle when data_end is empty"""
        if self.data_end:
            return self.data_end
        last_object = self.measurement_objects.order_by("timestamp").last()
        if last_object:
            self.data_end = last_object.timestamp
            self.save(update_fields=["data_end"])
            return self.data_end

    def get_od_filters(self):
        if self.od_filters is None:
            # noinspection PyArgumentList
            return [
                ArgosODFilter(from_port_line=origin.line, to_port_line=destination.line)
                for origin, destination in itertools.product(
                    self.enabled_port_lines or [], repeat=2
                )
            ] + [
                ArgosODFilter(from_polygon=origin, to_polygon=destination)
                for origin, destination in itertools.product(
                    self.polygons or [], repeat=2
                )
            ]
        return self.od_filters

    def get_port_line_from_direction(self, direction):
        return self.enabled_port_lines[self.directions.index(direction)]

    def get_polygon_from_direction(self, direction):
        return self.polygons[self.directions_pedestrians_cls.index(direction)]

    def clean_measurement_records_qualifier(
        self, measurement_records_gen: typing.Generator, default_qualifier: float = 1.0
    ):
        for record in measurement_records_gen:
            if record.get("qualifier", 0) >= 0:
                record.setdefault("qualifier", default_qualifier)
                yield record

    def clean_measurement_records_speeds(
        self,
        measurement_records_gen: typing.Generator,
        vehicle_classes: typing.Sequence[MeasuringObjectVehicleClass],
    ):
        measurement_records_gen, measurement_records_for_speed = itertools.tee(
            measurement_records_gen
        )
        speeds = [
            record["speed"]
            for record in measurement_records_for_speed
            if record.get("speed", None)
            and record["vehicle_class"] in vehicle_classes
            and record["speed"] < self.MAX_SPEED[record["vehicle_class"]]
        ]

        if speeds:
            std = np.std(speeds)
            avg = np.mean(speeds)
            min_speed = max([avg - 2 * std, 1])
            max_speed = avg + 2 * std
            # noinspection PyTypeChecker
            avg = int(round(avg))
        else:
            min_speed = 1
            max_speed = sys.maxsize
            avg = None

        for record in measurement_records_gen:
            if (
                record["vehicle_class"] in vehicle_classes
                and record.get("speed", None)
                and not (
                    min_speed
                    <= record.get("speed")
                    <= min([max_speed, self.MAX_SPEED[record["vehicle_class"]]])
                )
            ):
                record["speed"] = avg

            yield record

    def compile_records_from_raw(self, record_data):
        distance_map = {
            frozenset(
                (distance.from_port_line, distance.to_port_line)
            ): distance.distance
            / 100.0
            for distance in self.distances or []
        }
        od_filters_map = defaultdict(set)
        port_lines_indexed_by_line = {
            pl.line: pl for pl in self.enabled_port_lines or []
        }
        polygons_indexed_by_name = {pl.name: pl for pl in self.polygons or []}

        for od_filter_obj in self.get_od_filters():
            if od_filter_obj.from_port_line and od_filter_obj.to_port_line:
                od_filters_map[
                    port_lines_indexed_by_line[od_filter_obj.from_port_line].name
                ].add(port_lines_indexed_by_line[od_filter_obj.to_port_line].name)

            if od_filter_obj.from_polygon and od_filter_obj.to_polygon:
                od_filters_map[
                    polygons_indexed_by_name[od_filter_obj.from_polygon.name].name
                ].add(polygons_indexed_by_name[od_filter_obj.to_polygon.name].name)

        port_lines_name_to_id_map = self.port_lines_name_to_id_map
        pedestrian_name_to_id_map = self.pedestrian_name_to_id_map

        for record_data_entry in record_data:
            record = record_data_entry["raw"]
            if (
                record["destination"] in od_filters_map.get(record["origin"], set())
                and record["origin"]
                in {**port_lines_name_to_id_map, **pedestrian_name_to_id_map}
                and record["destination"]
                in {**port_lines_name_to_id_map, **pedestrian_name_to_id_map}
                and MeasuringObjectVehicleClass.has_value(record["vehicle_class"])
            ):
                int_map_to_use = (
                    port_lines_name_to_id_map
                    if not record["vehicle_class"].name
                    == ArgosVehicleClasses.PEDESTRIAN.name
                    else pedestrian_name_to_id_map
                )

                record_data_entry["argos_measurement_object_kwargs"] = {
                    "timestamp": record["origin_ts"],
                    "origin_id": int_map_to_use[record["origin"]],
                    "destination_id": int_map_to_use[record["destination"]],
                    "vehicle_class": MeasuringObjectVehicleClass(
                        record["vehicle_class"]
                    ),
                    "speed": record.get(
                        "speed",
                        (
                            None
                            if record["vehicle_class"].value
                            in [
                                ArgosVehicleClasses.PEDESTRIAN.value,
                            ]
                            else self.__class__.get_speed(
                                distance_map=distance_map,
                                origin=record["origin"],
                                origin_ts=record["origin_ts"],
                                destination=record["destination"],
                                destination_ts=record["destination_ts"],
                            )
                        ),
                    ),
                    "qualifier": record["qualifier"],
                    "object_id": record["object_id"],
                    "pedestrian_stations_ids": (
                        [int_map_to_use[station] for station in record["stations"]]
                        if record.get("stations")
                        else None
                    ),
                }
        return record_data, bool(distance_map)

    def add_raw_records(
        self,
        record_data: typing.List[dict],
        first_record_present=False,
        end_marker_received=False,
        heartbeat_time: datetime.datetime = None,
    ):
        """Base assumption: This function will only be used for streaming data"""
        kinesis_logger = logging.getLogger(settings.AKC_LOGGER_NAME)
        measurement_objects = [
            record["argos_measurement_object"]
            for record in record_data
            if "argos_measurement_object" in record
        ]

        self.data_count = self.data_count + len(measurement_objects)
        if self.is_endless or (not self.is_endless and end_marker_received):
            self.data_status = self.DATA_STATUS_VALID

        update_fields = ["data_count", "data_status"]

        if measurement_objects and not self.data_start and first_record_present:
            self.data_start = min(
                measurement_objects, key=operator.attrgetter("timestamp")
            ).timestamp
            update_fields.append("data_start")
            if hasattr(self, "upload") and not self.upload.measurement_time:
                self.upload.measurement_time = self.data_start
                self.upload.save(update_fields=["measurement_time"])

        # TODO: If measurement is_streamed don't set new data_end AFTER a fix for
        #  null data_end is implemented in
        #  measuring.views.measurement.ArgosMeasurementViewSet.
        #  _prepare_aqs_analysis_for_response function

        latest_data_end = (
            max(measurement_objects, key=operator.attrgetter("timestamp")).timestamp
            if measurement_objects
            else None
        )

        # Scheduled measurement:

        if not self.is_endless:
            # We have heartbeat_time and heartbeat_time is less than data_end
            if heartbeat_time and (not self.data_end or self.data_end > heartbeat_time):
                self.data_end = heartbeat_time
                update_fields.append("data_end")
            # We don't have data_end and last message has arrived
            elif latest_data_end and not self.data_end and end_marker_received:
                self.data_end = latest_data_end
                update_fields.append("data_end")
        else:
            # We have heartbeat, and it is greater than timestamp of every object in
            # this batch
            if heartbeat_time and (
                not latest_data_end or heartbeat_time > latest_data_end
            ):
                self.data_end = heartbeat_time
                update_fields.append("data_end")
            # We have latest_data_end
            elif latest_data_end:
                self.data_end = heartbeat_time
                update_fields.append("data_end")

        if heartbeat_time:
            self.data_end = heartbeat_time
            update_fields.append("data_end")
        elif (
            latest_data_end
            and (self.data_end and self.data_end < latest_data_end)
            and (self.is_endless or (not self.data_end and end_marker_received))
        ):
            self.data_end = latest_data_end
            update_fields.append("data_end")

        self.save(update_fields=update_fields)

        if measurement_objects:
            try:
                self.data_model.objects.bulk_create(
                    measurement_objects,
                    batch_size=5000,
                    ignore_conflicts=True,
                )
            except Exception as exc:
                entries = [record["entry"] for record in record_data]
                FailedMeasurementRecord.objects.create(
                    exc_type=type(exc).__name__,
                    exc_message=str(exc),
                    object_entries=entries,
                    import_stage=ArgosPermanentImportProcessingStage.BULK_INSERT_RECORDS,
                )
                kinesis_logger.exception(exc)

    def update_from_data_source(
        self,
        detect_pedestrian_intermediate_stations: bool = False,
        counting_status_cb: typing.Callable[[CountingStatus], None] = None,
        force_old_counting: bool = False,
    ):
        raw_data_records = self.data_source.load_raw_data_records(
            port_lines=self.port_lines,
            polygons=self.polygons,
            distances=self.distances,
            counting_status_cb=counting_status_cb,
            force_old_counting=force_old_counting,
            detect_pedestrian_intermediate_stations=detect_pedestrian_intermediate_stations,
        )
        raw_data_records = list(raw_data_records)

        object_id_counter = 1
        for record in raw_data_records:
            record["object_id"] = object_id_counter
            object_id_counter += 1

        record_data, is_speed_measured = self.compile_records_from_raw(
            record_data=[{"raw": record} for record in raw_data_records]
        )
        records = [
            record["argos_measurement_object_kwargs"]
            for record in record_data
            if "argos_measurement_object_kwargs" in record
        ]

        self.update_data_from_measurement_records(
            records, is_speed_measured=is_speed_measured
        )

    def update_data_from_measurement_records(
        self,
        measurement_records,
        *,
        is_speed_measured=None,
        default_qualifier=1.0,
    ):
        # TODO: They don't need to be generators anymore? Since we are only iterating
        #  through them multiple times.
        cleaned_measurement_records_gen = (
            copy.copy(record) for record in measurement_records
        )
        cleaned_measurement_records_gen = self.clean_measurement_records_qualifier(
            cleaned_measurement_records_gen, default_qualifier=default_qualifier
        )
        cleaned_measurement_records_gen = self.clean_measurement_records_speeds(
            cleaned_measurement_records_gen, [MeasuringObjectVehicleClass.BICYCLE]
        )
        cleaned_measurement_records_gen = self.clean_measurement_records_speeds(
            cleaned_measurement_records_gen,
            MeasuringObjectVehicleClass.vehicles_only_without_groups,
        )

        measured_objects = [
            ArgosMeasurementObject(**record, data_set=self)
            for record in cleaned_measurement_records_gen
        ]

        return self.update_data_from_measurement_objects(
            measured_objects,
            is_speed_measured=is_speed_measured,
        )

    def update_data_from_measurement_objects(
        self,
        measurement_objects,
        *,
        is_speed_measured=None,
    ):
        self.data_count = len(measurement_objects)
        if is_speed_measured is not None:
            self.data_is_speed_measured = is_speed_measured

        # Measurement is now complete
        self.data_status = self.DATA_STATUS_VALID

        update_fields = [
            "data_count",
            "data_is_speed_measured",
            "data_status",
        ]

        # Fallback when start and end date is not set, e.g. for old argos files missing
        # the end time header information!
        if self.data_start is None and measurement_objects:
            self.data_start = min(
                measurement_objects, key=operator.attrgetter("timestamp")
            ).timestamp
            update_fields.append("data_start")

        if measurement_objects and not self.data_end:
            self.data_end = max(
                measurement_objects, key=operator.attrgetter("timestamp")
            ).timestamp
            update_fields.append("data_end")

        self.save(update_fields=update_fields)

        self.data_model.objects.delete_by_data_set(self.id)
        if measurement_objects:
            self.data_model.objects.bulk_create(
                measurement_objects,
                batch_size=5000,
                ignore_conflicts=True,
            )

    def update_directions_from_port_lines(self):
        self.directions = ArgosPortLines.calculate_directions(self.enabled_port_lines)
        self.update_directions_valid()
        self.save(update_fields=["directions", "directions_valid"])

    def update_pedestrian_polygons_directions_from_polygons(self):
        self.directions_pedestrians_cls = ArgosPolygons.calculate_directions(
            self.polygons
        )
        self.update_directions_valid()
        self.save(update_fields=["directions_pedestrians_cls", "directions_valid"])

    def invalidate_directions(self):
        self.directions_valid = False
        self.save(update_fields=["directions_valid"])

    def update_directions_valid(self, save_changes_to_db=False):
        """
        Check if have directions for portlines as well as pedestrian polygons.

        TODO:   Caveat: This value will stay False if directions for polygons are not
                present in the database.
                Possibly we can keep track of directions for
                both object categories using separate boolean fields?
                At the same time, there doesn't seem to be a case where we would fill
                directions for one category and not the other.

        :param save_changes_to_db: Whether to save the updated column data or not
        """
        if (
            self.directions or self.directions_pedestrians_cls
        ) and not self.directions_valid:
            self.directions_valid = True
        elif (
            not self.directions
            and not self.directions_pedestrians_cls
            and self.directions_valid
        ):
            self.directions_valid = False

        if save_changes_to_db:
            self.save(update_fields=["directions_valid"])


class Measurement(models.Model, metaclass=ABCModelBase):
    """
    Class that represents the metadata and the measured data taken by
    a `MeasuringInstrument`.
    """

    # TODO: Add a way to tell the UI the number of errors that occurred when importing
    #  the data from the stream
    #   - Let's go for property-based

    instrument_type = _get_instrument_type_field()
    # used for building the file upload paths
    uuid = models.UUIDField(_("UUID"), default=uuid.uuid4)
    coordinates = gis_models.PointField(
        _("Coordinates"), geography=True, null=True, blank=True
    )
    # used to find an appropriate `MeasuringSite` object that matches the coordinates
    # with in the accuracy range
    accuracy = models.FloatField(_("Accuracy in meters"), null=True, blank=True)
    snapshot = models.ImageField(
        _("Snapshot"),
        upload_to=measurements_snapshot_directory_path,
        max_length=255,
        width_field="snapshot_width",
        height_field="snapshot_height",
        null=True,
        blank=True,
    )
    snapshot_width = models.PositiveSmallIntegerField(
        _("Snapshot width"), null=True, editable=False
    )
    snapshot_height = models.PositiveSmallIntegerField(
        _("Snapshot height"), null=True, editable=False
    )
    measuring_site = get_measuring_site_field(
        null=True, related_name="measurements", on_delete=models.PROTECT
    )
    creator = models.ForeignKey(
        "accounts.User",
        verbose_name=_("Creator"),
        on_delete=models.SET_NULL,
        related_name="created_measurements",
        null=True,  # measurements generated from command line do not require a creator
        editable=False,
    )
    created_at = models.DateTimeField(
        _("Created at"), auto_now_add=True, editable=False
    )
    owner = models.ForeignKey(
        "organizations.Organization",
        verbose_name=_("Owner"),
        on_delete=models.PROTECT,  # We might want to change this to `CASCADE`.
        blank=True,
    )
    direction_names = HStoreField(
        _("Direction names"),
        validators=[
            SubKeysValidator(
                keys=list(MeasuringObjectMultiDirection),
                strict=True,
            )
        ],
        null=True,
        blank=True,
    )
    is_accepted = models.BooleanField(
        _("Is accepted?"),
        default=True,
        help_text=_(
            "Indicates if the measurement has been accepted by the user. "
            "Unaccepted measurements can not be accessed."
        ),
    )
    is_being_deleted = models.BooleanField(
        _("Is being deleted?"), editable=False, default=False
    )
    is_merge = models.BooleanField(_("Is merge?"), editable=False, default=False)
    is_merge_valid = models.BooleanField(
        _("Is merge valid?"), editable=False, default=True
    )
    uploaded_by_instrument = get_measuring_instrument_field(
        "uploaded_measurements", on_delete=models.SET_NULL, null=True, many=True
    )

    remark = models.CharField(_("Remark"), max_length=256, null=True, blank=True)

    objects = models.Manager()

    class Meta:
        verbose_name = _("Measurement")
        verbose_name_plural = _("Measurements")
        default_related_name = "measurements"
        ordering = ["-created_at"]
        get_latest_by = "created_at"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._data_start = None

    def __str__(self):
        return (
            f'{self.measuring_site or "No site"} ({self.data_start} - {self.data_end})'
        )

    @classmethod
    def from_db(cls, db, field_names, values):
        # Workaround for the case that the image field has no width an/or height set
        # and the file path is set but the file cannot be found on the storage.
        # If this is the case, we get a FileNotFound exception because Django tries
        # to update file dimension when loading the instance from DB due to the
        # missing width / height values
        # and tries to open the file which fails.
        try:
            return super().from_db(db, field_names, values)
        except FileNotFoundError as exc:
            logger.warning(
                "File not found when loading `%s` instance (ID: %s): %s",
                cls.__name__,
                values[0],
                exc,
            )
            values = [
                (
                    None
                    if hasattr(cls._meta.concrete_fields[i], "storage")
                    and v in exc.filename
                    else v
                )
                for i, v in enumerate(values)
            ]
            return super().from_db(db, field_names, values)

    @property
    @abstractmethod
    def _rel_data_queryset_filter_lookup(self):
        return "data_set__base_ptr__measurement"

    @property
    @abstractmethod
    def _data_sets(self):
        # noinspection PyUnresolvedReferences
        return self.data_sets

    def duplicate(self, owner, *args, **kwargs) -> Measurement:
        new_measurement = deepcopy(self)
        new_measurement.id = None
        new_measurement.owner = owner
        new_measurement.uuid = uuid.uuid4()
        new_site = kwargs.get("measuring_site", None)
        if new_site is None:
            copy_values = model_to_dict(
                self.measuring_site, exclude=["id", "uuid", "owner"]
            )
            copy_values["uuid"] = uuid.uuid4()
            new_site, _ = MeasuringSite.objects.get_or_create(
                owner=owner,
                coordinates=self.measuring_site.coordinates,
                defaults=copy_values,
            )

        new_measurement.measuring_site = new_site
        new_measurement.save()

        argos_measurement = self.argos

        # Copy argos measurement
        new_argos_measurement = argos_measurement.duplicate(measurement=new_measurement)

        data_sets = list(
            MeasurementDataSet.objects.filter(measurement=argos_measurement)
        )

        # Copy snapshot image
        snapshot_file_path = str(self.snapshot)
        snapshot_file_name = os.path.basename(snapshot_file_path)
        if snapshot_file_name:
            new_snapshot_path = measurements_snapshot_directory_path(
                new_measurement, snapshot_file_name
            )
            default_storage.copy(snapshot_file_path, new_snapshot_path)
            new_measurement.snapshot = new_snapshot_path
            new_measurement.save()

        # Copy argos measurement data set & argos measurement data set
        for data_set in data_sets:
            orig_argos_measurement_data_set = data_set.argos

            new_data_set = data_set.duplicate(measurement=new_measurement)
            new_argos_data_set = orig_argos_measurement_data_set.duplicate(
                data_set=new_data_set, argos_measurement=new_argos_measurement
            )
            new_argos_data_set.uuid = new_data_set.uuid

            # Copy snapshot image
            snapshot_file_path = str(new_argos_data_set.snapshot)
            snapshot_file_name = os.path.basename(snapshot_file_path)
            if snapshot_file_name:
                new_snapshot_path = measurement_data_set_file_directory_path(
                    new_argos_data_set, snapshot_file_name
                )
                default_storage.copy(snapshot_file_path, new_snapshot_path)
                new_argos_data_set.snapshot = new_snapshot_path

            new_argos_data_set.save()

            # copy measurement objects
            orig_measurement_objects = (
                orig_argos_measurement_data_set.data_model.objects.filter(
                    data_set=orig_argos_measurement_data_set
                ).values(
                    additional_fields=["sampled_time"],
                    exclude=["data_set", "origin", "destination"],
                )
            )
            new_measurement_objects = []
            for measurement_object in orig_measurement_objects:
                argos_measurement_obj = orig_argos_measurement_data_set.data_model(
                    **measurement_object, data_set=orig_argos_measurement_data_set
                )
                new_measurement_objects.append(
                    argos_measurement_obj.duplicate(data_set=new_argos_data_set)
                )

            new_argos_data_set.update_data_from_measurement_objects(
                measurement_objects=new_measurement_objects,
                is_speed_measured=new_data_set.data_is_speed_measured,
            )

            # copy measurement tracks
            orig_measurement_tracks = ArgosAnalysisTrackObject.objects.filter(
                data_set=orig_argos_measurement_data_set
            ).values(exclude=["data_set"])
            new_measurement_tracks = []
            for measurement_track in orig_measurement_tracks:
                measurement_track_obj = ArgosAnalysisTrackObject(
                    **measurement_track, data_set=new_argos_data_set
                )
                new_measurement_tracks.append(
                    measurement_track_obj.duplicate(data_set=new_argos_data_set)
                )

            ArgosAnalysisTrackObject.objects.bulk_create(
                new_measurement_tracks,
                batch_size=5000,
                ignore_conflicts=True,
            )

            # copy argos measurement upload
            try:
                upload = ArgosMeasurementUpload.objects.get(
                    data_set=orig_argos_measurement_data_set
                )
            except ArgosMeasurementUpload.DoesNotExist:
                # it seems that measurement doesn't have upload entity
                pass
            else:
                upload.duplicate(data_set=new_argos_data_set)

        new_measurement.save()

        return new_measurement

    def save(self, *args, **kwargs):
        if not self.owner_id and self.creator:
            self.owner = self.creator.organization
        return super().save(*args, **kwargs)

    @property
    def data_set(self) -> ArgosMeasurementDataSet:
        return self._data_sets.get()

    @property
    def data_model(self):
        # noinspection PyUnresolvedReferences
        return apps.get_model("data", "AggDataForTerminatedUploads")

    @property
    def data(self):
        # join data on concrete `MeasurementDataSet` relation
        return self.data_model.objects.filter(
            **{self._rel_data_queryset_filter_lookup: self}
        )

    @property
    def measurement_name(self):
        return self.data_set.upload.name if hasattr(self.data_set, "upload") else "N/A"

    @property
    def data_start(self) -> typing.Union[datetime.datetime, None]:
        if self._data_start:
            return self._data_start

        start_times = [
            data_set.data_start
            for data_set in self._data_sets.all()
            if data_set.data_start is not None
        ]
        if not start_times:
            return
        return min(start_times)

    @data_start.setter
    def data_start(self, value: typing.Union[datetime.datetime, None]):
        """This setter is mainly being used to support queryset annotation"""
        self._data_start = value

    @property
    def data_end(self) -> typing.Union[datetime.datetime, None]:
        end_times = [
            data_set.data_end
            for data_set in self._data_sets.all()
            if data_set.data_end is not None
        ]
        if not end_times:
            return
        return max(end_times)

    @property
    def data_count(self):
        return sum(data_set.data_count for data_set in self._data_sets.all())

    @property
    def data_is_speed_measured(self):
        return any(
            data_set.data_is_speed_measured for data_set in self._data_sets.all()
        )

    @property
    def data_is_stale(self):
        return any(
            data_set.data_status == data_set.DATA_STATUS_STALE
            for data_set in self._data_sets.all()
        )

    def analyze(self, *args, **kwargs):
        additional_fields = kwargs.pop("additional_fields", [])
        return MeasurementDataAnalysisQuerySet(
            self.data.values(additional_fields=additional_fields),
            *args,
            **kwargs,
        )

    def analyze_vehicles(self, *args, **kwargs):
        return MeasurementDataAnalysisQuerySet(
            self.data.filter(
                ~Q(vehicle_class=MeasuringObjectVehicleClass.PEDESTRIAN),
                ~Q(vehicle_class=MeasuringObjectVehicleClass.BICYCLE),
            ).values(),
            *args,
            **kwargs,
        )

    def analyze_pedestrians(self, *args, **kwargs):
        return MeasurementDataAnalysisQuerySet(
            self.data.filter(
                vehicle_class=MeasuringObjectVehicleClass.PEDESTRIAN
            ).values(),
            *args,
            **kwargs,
        )

    def analyze_bicycles(self, *args, **kwargs):
        return MeasurementDataAnalysisQuerySet(
            self.data.filter(
                vehicle_class=MeasuringObjectVehicleClass.PEDESTRIAN
            ).values(),
            *args,
            **kwargs,
        )

    def pdf_report(self, file_io: BinaryIO, *args, **kwargs) -> None:
        # noinspection PyTypeChecker
        get_pdf_reporter(self.instrument_type, self, *args, **kwargs).report(file_io)

    def xls_report(self, file_io: BinaryIO, *args, **kwargs) -> None:
        # noinspection PyTypeChecker
        get_xls_reporter(self.instrument_type, self, *args, **kwargs).report(file_io)

    def invalidate_merge(self):
        if not self.is_merge:
            return
        self.is_merge_valid = False
        self.save(update_fields=["is_merge_valid"])

    def get_clean_direction_names(self) -> dict:
        return self.direction_names

    def get_direction_names_for_measured_obj(
        self, data_object: ArgosMeasurementObject
    ) -> dict[str, str]:
        return self.get_clean_direction_names()

    def get_unix_csv_exporter(
        self,
        chunk_size=CSV_EXPORTER_DEFAULT_CHUNK_SIZE,
        vehicle_classes=None,
        include_intermediate_stations=False,
    ):
        return MeasurementUnixCsvExporterFactory(
            self,
            include_intermediate_stations=include_intermediate_stations,
        ).get_csv_exporter(
            vehicle_classes,
            chunk_size,
        )

    def get_excel_csv_exporter(
        self, chunk_size=CSV_EXPORTER_DEFAULT_CHUNK_SIZE, vehicle_classes=None
    ):
        return MeasurementExcelCsvExporterFactory(self).get_csv_exporter(
            vehicle_classes, chunk_size
        )

    def to_unix_csv(
        self,
        file_obj: typing.BinaryIO,
        vehicle_classes: typing.Sequence = None,
        chunk_size=CSV_EXPORTER_DEFAULT_CHUNK_SIZE,
        include_intermediate_stations=False,
    ):
        self.get_unix_csv_exporter(
            vehicle_classes=vehicle_classes,
            chunk_size=chunk_size,
            include_intermediate_stations=include_intermediate_stations,
        ).to_file(file_obj)

    def to_excel_csv(
        self,
        file_obj: typing.BinaryIO,
        vehicle_classes: typing.Sequence = None,
        chunk_size=CSV_EXPORTER_DEFAULT_CHUNK_SIZE,
    ):
        self.get_excel_csv_exporter(
            vehicle_classes=vehicle_classes, chunk_size=chunk_size
        ).to_file(file_obj)


class ArgosMeasurement(Measurement):
    base_ptr = models.OneToOneField(
        Measurement,
        on_delete=models.CASCADE,
        parent_link=True,
        primary_key=True,
        related_name="argos",
    )
    direction_names_pedestrians_cls = HStoreField(
        _("Pedestrian Polygon Direction names"),
        validators=[
            SubKeysValidator(
                keys=list(MeasuringObjectMultiDirection),
                strict=True,
            )
        ],
        null=True,
        blank=True,
    )

    def save(self, *args, **kwargs):
        self.instrument_type = ARGOS_INSTRUMENT_TYPE
        return super().save(*args, **kwargs)

    class Meta:
        verbose_name = _("ARGOS measurement")
        verbose_name_plural = _("ARGOS measurements")
        default_related_name = "argos_measurements"

    objects = ArgosMeasurementManager()

    @property
    def _rel_data_queryset_filter_lookup(self):
        return "data_set__argos_measurement"

    @property
    def _data_sets(self):
        return self.argos_data_sets

    @property
    def can_be_deleted(self) -> bool:
        return all(dataset.is_counting_complete for dataset in self._data_sets.all())

    @property
    def can_be_recounted(self) -> bool:
        return all([dataset.can_be_recounted for dataset in self._data_sets.all()])

    def _infer_data_set_creator(self, creator):
        if creator is None:
            creator = self.creator
        assert (
            creator
        ), f"Either provide the `creator` or set `{self.__class__.__name__}.creator`"
        return creator

    @property
    def directions(self):
        # use `dict.fromkeys` to emulate ordered set
        return list(
            dict.fromkeys(
                itertools.chain(
                    *[data_set.directions or [] for data_set in self._data_sets.all()]
                )
            ).keys()
        )

    @property
    def directions_pedestrians_cls(self):
        # use `dict.fromkeys` to emulate ordered set
        return list(
            dict.fromkeys(
                itertools.chain(
                    *[
                        data_set.directions_pedestrians_cls or []
                        for data_set in self._data_sets.all()
                    ]
                )
            ).keys()
        )

    @property
    def directions_valid(self):
        return all(data_set.directions_valid for data_set in self._data_sets.all())

    @property
    def data_sources(self):
        # use `dict.fromkeys` to emulate ordered set
        return list(
            dict.fromkeys(
                [data_set.data_source_type for data_set in self._data_sets.all()]
            ).keys()
        )

    @property
    def port_lines_name_to_id_map(self) -> dict[str, int]:
        return self._data_sets.first().port_lines_name_to_id_map

    @property
    def port_lines_id_to_name_map(self) -> dict[int, str]:
        return self._data_sets.first().port_lines_id_to_name_map

    @property
    def pedestrian_name_to_id_map(self) -> dict[str, int]:
        return self._data_sets.first().pedestrian_name_to_id_map

    @property
    def pedestrian_polygons_id_to_name_map(self) -> dict[int, str]:
        return self._data_sets.first().pedestrian_polygons_id_to_name_map

    @property
    def pedestrians_polygons_neighbor_map(
        self,
    ) -> dict[MeasuringObjectMultiDirection, list[MeasuringObjectMultiDirection]]:
        """For each direction, get the left and right neighbor by name"""
        sorted_directions = MeasuringObjectMultiDirection.get_clockwise_sorted()

        pedestrian_polygon_directions_indexes = sorted(
            sorted_directions.index(direction)
            for direction in self.directions_pedestrians_cls
        )
        directions_neighbor_map = {
            sorted_directions[origin_index]: [
                sorted_directions[
                    (
                        pedestrian_polygon_directions_indexes[-1]
                        if index == 0
                        else pedestrian_polygon_directions_indexes[index - 1]
                    )
                ],
                sorted_directions[
                    (
                        pedestrian_polygon_directions_indexes[0]
                        if index == len(pedestrian_polygon_directions_indexes) - 1
                        else pedestrian_polygon_directions_indexes[index + 1]
                    )
                ],
            ]
            for index, origin_index in enumerate(pedestrian_polygon_directions_indexes)
        }

        neighbor_map = {}
        for origin, neighbors in directions_neighbor_map.items():
            # We can handle this more elegantly but time is short
            if origin in neighbors:
                return None
            neighbor_map[origin] = [
                neighbors[0],
                neighbors[1],
            ]
        return neighbor_map

    def duplicate(self, *args, **kwargs):
        new_argos_measurement = deepcopy(self)
        if "measurement" in kwargs:
            new_argos_measurement.base_ptr = kwargs["measurement"]
        new_argos_measurement.id = None
        new_argos_measurement.save()

        return new_argos_measurement

    def adopt_snapshot_from_data_set(self, data_set: ArgosMeasurementDataSet):
        self.snapshot = str(data_set.snapshot)
        self.snapshot_width = data_set.snapshot_width
        self.snapshot_height = data_set.snapshot_height
        self.save(update_fields=["snapshot", "snapshot_width", "snapshot_height"])

    def create_data_set(self, measuring_instrument=None, **kwargs):
        if not self.pk:
            self.save()
        data_set = ArgosMeasurementDataSet.objects.create(
            argos_measurement=self, measuring_instrument=measuring_instrument, **kwargs
        )
        if not self.snapshot and data_set.snapshot:
            self.adopt_snapshot_from_data_set(data_set)
        return data_set

    def import_data_set_from_measurement_file(self, f, creator=None, **kwargs):
        data_set = ArgosMeasurementDataSet.objects.import_from_measurement_file(
            f,
            measurement=self,
            creator=self._infer_data_set_creator(creator),
            detect_pedestrian_intermediate_stations=not self.is_merge,
            **kwargs,
        )
        self._set_missing_direction_names_from_port_lines_using_dataset(data_set)
        return data_set

    def merge_data_sets_from_measurement_files(self, *f_objs, creator=None, **kwargs):
        return ArgosMeasurementDataSet.objects.merge_from_measurement_files(
            *f_objs,
            measurement=self,
            creator=self._infer_data_set_creator(creator),
            **kwargs,
        )

    def import_data_set_from_data_file(self, f, **kwargs):
        return ArgosMeasurementDataSet.objects.import_from_data_file(
            f, measurement=self, **kwargs
        )

    def create_data_set_from_random_data(self, data_start, data_end, **kwargs):
        return ArgosMeasurementDataSet.objects.generate_from_random_data(
            data_start=data_start, data_end=data_end, measurement=self, **kwargs
        )

    def update_from_data_source(
        self, counting_status_cb: typing.Callable[[CountingStatus], None] = None
    ):
        updated = False
        for data_set in self._data_sets.filter(
            data_status=MeasurementDataSet.DATA_STATUS_STALE
        ):
            updated = self.update_from_data_set(
                data_set,
                counting_status_cb,
                detect_pedestrian_intermediate_stations=not self.is_merge,
            )
        return updated

    def update_from_data_set(
        self,
        data_set,
        counting_status_cb: typing.Callable[[CountingStatus], None] = None,
        force_old_counting: bool = False,
        detect_pedestrian_intermediate_stations: bool = False,
    ):
        if data_set.data_status != MeasurementDataSet.DATA_STATUS_STALE:
            return False
        data_set.update_from_data_source(
            counting_status_cb=counting_status_cb,
            force_old_counting=force_old_counting,
            detect_pedestrian_intermediate_stations=detect_pedestrian_intermediate_stations,
        )
        self._set_missing_direction_names_from_port_lines_using_dataset(data_set)
        return True

    def _set_missing_direction_names_from_port_lines_using_dataset(
        self, data_set, save_changes_to_db=True
    ):
        # finally set missing direction names from port lines
        direction_names = dict(self.direction_names or {})
        if data_set.enabled_port_lines:
            for index, direction in enumerate(data_set.directions):
                if index >= len(data_set.enabled_port_lines):
                    continue

                name = data_set.enabled_port_lines[index].name
                # If a direction already exists for this portline, remove it
                if name in direction_names.values():
                    direction_names = {
                        key: value
                        for key, value in direction_names.items()
                        if value != name
                    }
                direction_names.setdefault(direction, name)

        # And set missing direction names from polygons
        direction_names_pedestrians_cls = dict(
            self.direction_names_pedestrians_cls or {}
        )
        if data_set.polygons:
            for ind, direction in enumerate(data_set.directions_pedestrians_cls):
                if ind >= len(data_set.polygons):
                    continue
                # If a direction already exists for this polygon, remove it
                name = data_set.polygons[ind].name
                if name in direction_names_pedestrians_cls.values():
                    direction_names_pedestrians_cls = {
                        key: value
                        for key, value in direction_names_pedestrians_cls.items()
                        if value != name
                    }
                direction_names_pedestrians_cls.setdefault(direction, name)

        # Update and save
        if (
            direction_names != self.direction_names
            or direction_names_pedestrians_cls != self.direction_names_pedestrians_cls
        ):
            self.direction_names = direction_names
            self.direction_names_pedestrians_cls = direction_names_pedestrians_cls

            if save_changes_to_db:
                self.save(
                    update_fields=["direction_names", "direction_names_pedestrians_cls"]
                )

    def set_missing_direction_names_from_port_lines_using_dataset(
        self, data_set, save_changes_to_db=True
    ):
        """
        To avoid calling protected member
        """
        self._set_missing_direction_names_from_port_lines_using_dataset(
            data_set, save_changes_to_db=save_changes_to_db
        )

    def get_clean_direction_names(self):
        return {
            direction: (self.direction_names or {}).get(direction, None)
            for direction in self.directions
        }

    def get_clean_pedestrian_direction_names(self) -> dict:
        return {
            direction: (self.direction_names_pedestrians_cls or {}).get(direction, None)
            for direction in self.directions_pedestrians_cls
        }

    def get_direction_names_for_measured_obj(self, data_object: ArgosMeasurementObject):
        return (
            self.direction_names
            if data_object["vehicle_class"] != MeasuringObjectVehicleClass.PEDESTRIAN
            else self.direction_names_pedestrians_cls
        )


# noinspection PyUnusedLocal
@receiver(pre_save, sender=ArgosMeasurement)
def create_measuring_site_if_not_exists(sender, instance, **kwargs):
    # Instance.id will be None whenever a new measurement is being created,
    # we ignore those
    if instance.id is None:
        pass

    else:
        curr = instance
        prev = ArgosMeasurement.objects.get(id=instance.id)

        if curr.owner != prev.owner:
            if not MeasuringSite.objects.filter(
                owner=curr.owner, coordinates=curr.measuring_site.coordinates
            ).exists():
                new_site = deepcopy(prev.measuring_site)
                new_site.id = None
                new_site.uuid = uuid.uuid4()
                new_site.owner = curr.owner
                new_site.save()

                curr.measuring_site = new_site
            else:
                curr.measuring_site = MeasuringSite.objects.get(
                    owner=curr.owner, coordinates=curr.measuring_site.coordinates
                )


# noinspection PyUnusedLocal
def measuring_sites_street_map_directory_path(instance, filename):
    return "measuring_sites/{}/static_map.png".format(instance.uuid)


class MeasuringSite(models.Model):
    """
    Class that represents the location where one or more `Measurement`s were taken.

    A `MeasuringSite` instance is uniquely identified by its coordinates in a
    certain range.
    Unfortunately, PostGIS does not allow for any sort of CONSTRAINT to
    handle distances, but it gives distance query lookups,
    so we can handle this case
    on application layer ourselves.
    """

    # used for building the file upload paths
    uuid = models.UUIDField(_("UUID"), default=uuid.uuid4)

    name = models.CharField(_("Name"), max_length=150, blank=True)
    coordinates = gis_models.PointField(_("Coordinates"), geography=True)

    address_street = models.CharField(_("Address Street"), max_length=150, blank=True)
    address_postal_code = models.CharField(_("Postal Code"), max_length=15, blank=True)
    address_city = models.CharField(_("City"), max_length=70, blank=True)
    address_region = models.CharField(_("Region"), max_length=70, blank=True)
    address_country_code = models.CharField(
        _("Country"), max_length=2, blank=True, choices=COUNTRY_CHOICES
    )

    creator = models.ForeignKey(
        "accounts.User",
        verbose_name=_("Creator"),
        on_delete=models.SET_NULL,
        related_name="created_measuring_sites",
        null=True,  # measuring sites generated from cmd line do not require a creator
        editable=False,
    )
    created_at = models.DateTimeField(
        _("Created at"), auto_now_add=True, editable=False
    )
    owner = models.ForeignKey(
        "organizations.Organization",
        verbose_name=_("Owner"),
        on_delete=models.PROTECT,  # We might want to change this to `CASCADE`.
        blank=True,
    )

    static_map = models.ImageField(
        _("Static map"),
        upload_to=measuring_sites_street_map_directory_path,
        max_length=255,
        width_field="static_map_width",
        height_field="static_map_height",
        null=True,
        blank=True,
    )
    static_map_width = models.PositiveSmallIntegerField(
        _("Static map width"), null=True, editable=False
    )
    static_map_height = models.PositiveSmallIntegerField(
        _("Static map height"), null=True, editable=False
    )

    is_being_deleted = models.BooleanField(_("Is being deleted?"), default=False)

    objects = MeasuringSiteManager.from_queryset(MeasuringSiteQuerySet)()

    class Meta:
        verbose_name = _("Measuring Site")
        verbose_name_plural = _("Measuring Sites")
        default_related_name = "measuring_sites"
        unique_together = (
            "owner",
            "coordinates",
        )

    def __str__(self):
        return self.name

    def __init__(self, *args, **kwargs):
        self._download_static_map = kwargs.pop("download_static_map", False)
        self._download_address = kwargs.pop("download_address", False)

        super().__init__(*args, **kwargs)

        if self._download_static_map:
            self.download_static_map()
        if self._download_address:
            self.download_address()

    def duplicate(self, new_owner) -> MeasuringSite:
        new_site = deepcopy(self)
        new_site.id = None
        new_site.uuid = uuid.uuid4()
        new_site.owner = new_owner
        new_site.save()

        measurements = Measurement.objects.filter(measuring_site=self.id)
        for measurement in measurements:
            measurement.duplicate(owner=new_owner, measuring_site=new_site)

        return new_site

    def download_static_map(self):
        if not self.coordinates:
            return False
        # noinspection PyUnresolvedReferences
        file_io = get_static_map_with_centered_marker(
            lat=self.coordinates.y, lon=self.coordinates.x, width=720, height=480
        )
        self.static_map = File(file_io, "static_map.png")
        return True

    def download_address(self):
        if not self.coordinates:
            return
        # noinspection PyUnresolvedReferences
        address = reverse_geocode(lat=self.coordinates.y, lon=self.coordinates.x)
        self.address_postal_code = address["postal_code"]
        self.address_city = address["city"]
        self.address_region = address["region"]
        self.address_country_code = address["country_code"]
        self.address_street = address["street"]

    def save(self, *args, **kwargs):
        if not self.name:
            if all([self.address_street, self.address_postal_code, self.address_city]):
                self.name = "{}, {} {}".format(
                    self.address_street, self.address_postal_code, self.address_city
                )
            else:
                self.name = ", ".join(map(str, self.coordinates.tuple))

        if not self.owner_id and self.creator:
            self.owner_id = self.creator.organization_id

        if not self.static_map and self._download_static_map:
            self.download_static_map()

        if (
            not self.address_postal_code
            and not self.address_city
            and not self.address_region
            and not self.address_country_code
            and not self.address_street
            and self._download_address
        ):
            self.download_address()

        super().save(*args, **kwargs)


class AirGreenMeasurement(Measurement):
    base_ptr = models.OneToOneField(
        Measurement,
        on_delete=models.CASCADE,
        parent_link=True,
        primary_key=True,
        related_name="airgreen",
    )

    def save(self, *args, **kwargs):
        self.instrument_type = AIR_GREEN_INSTRUMENT_TYPE
        return super().save(*args, **kwargs)

    class Meta:
        verbose_name = _("AirGreen measurement")
        verbose_name_plural = _("AirGreen measurements")
        default_related_name = "airgreen_measurements"
        permissions = [
            ("can_create_airgreen_measurement", _("Can create AirGreen measurement"))
        ]

    objects = AirGreenMeasurementManager()

    @property
    def _rel_data_queryset_filter_lookup(self):
        return "data_set__airgreen_measurement"

    @property
    def _data_sets(self):
        return self.airgreen_data_sets

    def create_data_set(self, measuring_instrument=None, **kwargs):
        if not self.pk:
            self.save()
        data_set = AirGreenMeasurementDataSet.objects.create(
            airgreen_measurement=self,
            measuring_instrument=measuring_instrument,
            **kwargs,
        )
        return data_set


class AirGreenMeasurementDataSet(MeasurementDataSet):
    data_model = None

    base_ptr = models.OneToOneField(
        MeasurementDataSet,
        on_delete=models.CASCADE,
        parent_link=True,
        primary_key=True,
        related_name="airgreen",
    )
    airgreen_measurement = models.ForeignKey(
        "measuring.AirGreenMeasurement",
        verbose_name=_("AirGreen measurement"),
        on_delete=models.CASCADE,
        related_name="airgreen_data_sets",
    )

    class Meta:
        verbose_name = _("AirGreen measurement data set")
        verbose_name_plural = _("AirGreen measurement data sets")
        default_related_name = "airgreen_data_sets"

    objects = AirGreenMeasurementDataSetManager()


class FailedMeasurementUpload(models.Model):
    task_status = models.OneToOneField(
        UserTaskStatus, null=False, on_delete=models.CASCADE
    )
    error_code = models.CharField(max_length=255, blank=True)
    error_text = models.TextField(null=True, blank=True)
    creator_user = models.ForeignKey(
        "accounts.User",
        verbose_name=_("Creator Or Owner of Creating Device"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        editable=False,
    )
    creator_device = models.ForeignKey(
        "measuring.MeasuringInstrument",
        verbose_name=_("Creating Device"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        editable=False,
    )
    creator_organization = models.ForeignKey(
        "organizations.Organization",
        verbose_name=_("Owner"),
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        default=None,
    )
    # artifact = models.OneToOneField(
    #     UserTaskStatus, on_delete=models.CASCADE, null=True, default=None
    # )
    resolved = models.BooleanField(null=True, blank=True, default=False)


class FailedMeasurementFile(models.Model):
    file = models.FileField(upload_to=get_failed_measurement_file_path, max_length=512)
    failed_upload = models.ForeignKey(
        "FailedMeasurementUpload",
        related_name="files",
        on_delete=models.CASCADE,
        editable=False,
    )


class FailedMeasurementRecord(models.Model):
    # TODO: Dataset uuid would be great here
    measurement = _get_measurement_field(
        on_delete=models.CASCADE, null=True, related_name="failed_measurement_records"
    )
    exc_type = models.TextField()
    exc_message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    object_entries = ArrayField(base_field=KinesisDataEntryField())
    import_stage = ArgosPermanentImportProcessingStageField(
        verbose_name=_("Import stage when this error occurred"),
        default=ArgosPermanentImportProcessingStage.PRE_PROCESS_RECORDS,
    )
