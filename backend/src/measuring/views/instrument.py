# -*- coding: utf-8 -*-

import csv
import json
import logging
import time
import typing
from io import StringIO

from django.core.exceptions import ObjectDoesNotExist
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.mail import send_mail
from django.db.models import Count, F, Q
from django.http import FileResponse, Http404
from django.utils import timezone
from drf_yasg.utils import no_body, swagger_auto_schema
from rest_framework import mixins, serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework.generics import get_object_or_404
from rest_framework.parsers import FileUploadParser
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import GenericViewSet

from accounts.conf import settings as accounts_settings
from accounts.permissions import (
    HasPermissions,
    IsAuthenticatedUser,
    IsDistributorUser,
    IsObjectCreator,
    IsSuperUser,
)
from measuring.configuration.exceptions import (
    MeasuringInstrumentArgosMissingProvision,
    MeasuringInstrumentConfigurationNotSupported,
    MeasuringInstrumentProvisioningDataValidationError,
    MeasuringInstrumentRMSNotArgosDevice,
    MeasuringInstrumentRMSNotSupported,
    MeasuringInstrumentTeltonikaOperationError,
    TeltonikaOperationError,
)
from measuring.configuration.provision import argos_provision
from measuring.models import (
    AIR_GREEN_INSTRUMENT_TYPE,
    ARGOS_INSTRUMENT_TYPE,
    AirGreenMeasurement,
    ArgosInstrumentConfiguration,
    MeasuringInstrument,
)
from measuring.serializers import (
    ArgosInstrumentConfigurationSerializer,
    ArgosInstrumentConfigurationSerializerWithNestedCreator,
    ArgosInstrumentProvisionResponseSerializer,
    ArgosInstrumentProvisionSerializer,
    ArgosInstrumentTeltonikaRMSInfoSerializer,
    InstrumentIPAddressRequestDataSerialier,
    InstrumentIPAddressRequestSerializer,
    MeasuringInstrumentPatchSerializer,
    MeasuringInstrumentSerializer,
    MeasuringInstrumentSerializerWithNestedOwner,
    MeasuringInstrumentUpdateSerializer,
)
from measuring.tasks import delete_measuring_instrument
from measuring.utils.argos.custom_decryption import get_decrypted_key_data
from measuring.utils.argos.encryption import (
    ArgosBase64DecodeException,
    ArgosDecryptException,
    ArgosSignatureException,
    decrypt_and_verify_data,
)
from measuring.views.base import MeasuringViewSet
from organizations.models import Customer
from system.exceptions import (
    PatchConfirmInstrumentAlreadyConfirmed,
    PatchConfirmInstrumentNotProvisionedYet,
    SystemUpdateAllocateInstrumentNotProvisionedYet,
    SystemUpdateAllocateInstrumentTypeDoesNotMatch,
    SystemUpdateAllocateInstrumentVersionDoesNotMatch,
)
from system.models import MeasuringInstrumentPatch, MeasuringInstrumentUpdate, Patch
from utils.drf.exceptions import Conflict
from utils.drf.serializers import CoordinatesField, serializer_class_factory
from utils.drf.views import ReadOnlyModelViewSetExt

logger = logging.getLogger(__name__)


class MeasuringInstrumentViewSet(MeasuringViewSet):
    """
    API endpoint that allows measuring instruments to be viewed or edited.

    retrieve:
    Return the given measuring instrument.

    list:
    Return a list of all the existing measuring instruments.

    create:
    Create a new measuring instrument instance.

    delete:
    Delete an existing measuring instrument instance.

    partial_update:
    Change an existing measuring instrument instance.

    update:
    Update an existing measuring instrument instance.
    """

    permission_classes = (IsAuthenticatedUser,)
    queryset = MeasuringInstrument.objects.all()
    serializer_class = MeasuringInstrumentSerializer
    filterset_fields = ["instrument_type", "owner"]
    lookup_field = "serial"

    def get_permissions(self):
        if self.action == "provision_argos":
            return [HasPermissions(["can_provision_argos_instrument"])]
        elif self.action in (
            "create",
            "update",
            "destroy",
        ):
            self.permission_classes = [IsSuperUser]
        elif self.action == "partial_update":
            self.permission_classes = [IsSuperUser | IsDistributorUser]
        return [permission_class() for permission_class in self.permission_classes]

    def _get_queryset(self, queryset):
        if getattr(self, "swagger_fake_view", False):
            return queryset

        # `organization.Distributor` users are allowed to query all
        # `measuring.MeasuringInstrument` instances they either have owned by
        # themselves or owned by one of their `organization.Customer` users.
        if (
            not self.request.user.is_anonymous
            and self.request.user.organization.is_distributor
            and not self.request.user.is_superuser
        ):
            queryset = MeasuringInstrument.objects.filter(
                Q(owner=self.request.user.organization)
                | Q(owner__parent_distributor=self.request.user.organization)
            )

        queryset = queryset.select_related(
            "owner", "argos_status", "owner__organization_admin_user"
        )

        return (
            queryset.add_number_of_configurations_for_owner(
                self.request.user.organization.id, name="n_configurations"
            ).annotate(
                n_patches=Count(
                    "patches",
                    filter=(
                        None if self.request.user.is_superuser else ~Q(patches__file="")
                    ),
                )
            )
            if not self.request.user.is_anonymous
            else queryset
        )

    def get_queryset(self):
        # provisioning user can access all instruments
        if self.action == "provision_argos":
            return self.queryset

        return self._get_queryset(super().get_queryset())

    def get_serializer_class(self):
        if self.action == "provision_argos":
            return ArgosInstrumentProvisionSerializer
        if self.action == "set_wifi_ip_address":
            return InstrumentIPAddressRequestSerializer
        if self.request.user.organization.is_distributor:
            return MeasuringInstrumentSerializerWithNestedOwner
        return super().get_serializer_class()

    def get_authenticate_header(self, request):
        if self.action == "set_wifi_ip_address":
            return '{} realm="{}"'.format(
                "ARGOS-alt",
                "device",
            )
        return super().get_authenticate_header(request)

    def get_serializer(self, *args, **kwargs):
        serializer = super().get_serializer(*args, **kwargs)
        # `organization.Distributor` users are allowed to set the owner of the
        # `measuring.MeasuringInstrument` object to one of their
        # `organization.Customer` users.
        if self.action in ("partial_update",):
            serializer.fields["serial"].read_only = not self.request.user.is_superuser
            serializer.fields["owner"].read_only = (
                not self.request.user.organization.is_distributor
                and not self.request.user.is_superuser
            )
            if not self.request.user.is_superuser:
                serializer.fields["owner"].queryset = Customer.objects.filter(
                    parent_distributor=self.request.user.organization
                )

            # Only a superuser can change billing fields
            # (post_paid_enabled, flat_rate...) when there is an active flat rate!
            if (
                not self.request.user.is_superuser
                and serializer.instance
                and serializer.instance.is_flat_rate_active
            ):
                serializer.fields["flat_rate_start_date"].read_only = True
                serializer.fields["flat_rate_end_date"].read_only = True
                serializer.fields["postpaid_enabled"].read_only = True

        if self.action == "status_argos":
            if not self.request.user.is_superuser:
                del serializer.fields["jetpack_version"]
                del serializer.fields["jetson_version"]

        if self.action in ("partial_update", "update", "create"):
            if self.request.user.is_superuser:
                serializer.fields["version"].read_only = False

        return serializer

    def perform_update(self, serializer):
        if serializer.validated_data.get("flat_rate_change_confirmed", False):
            user = self.request.user
            validated_data = serializer.validated_data
            send_mail(
                "Flat rate activation",
                f"{user} ({user.organization.name}) activated"
                f" the flat rate for device {serializer.instance}:\nUser:"
                f" {user}\nOrganization:"
                f" {user.organization.name}\nMaster data ID:"
                f" {user.organization.master_data_id}\nInstrument type:"
                f" {serializer.instance.instrument_type}\nInstrument serial:"
                f" {serializer.instance.serial}\nStart Date:"
                f" {validated_data.get('flat_rate_start_date', None) or '—'}\nEnd"
                " Date:"
                f" {validated_data.get('flat_rate_end_date', None) or '—'}",
                None,
                [accounts_settings.ACCOUNTS_BILLING_EMAIL],
            )
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        self.perform_delayed_destroy(delete_measuring_instrument)

    @swagger_auto_schema(
        request_body=ArgosInstrumentProvisionSerializer,
        responses={200: ArgosInstrumentProvisionResponseSerializer},
    )
    @action(
        detail=False,
        methods=["put"],
        url_name="argos-provision",
        url_path="(?P<serial>[^/.]+)/provision/argos",
    )
    def provision_argos(self, request, serial=None):
        measuring_instrument, _ = MeasuringInstrument.objects.get_or_create(
            serial=serial,
            defaults={
                "owner": request.user.organization,
                "instrument_type": ARGOS_INSTRUMENT_TYPE,
            },
        )

        provision_serializer = self.get_serializer(data=request.data)
        provision_serializer.is_valid(raise_exception=True)
        try:
            provision_result = argos_provision(
                measuring_instrument=measuring_instrument,
                jetpack_version=provision_serializer.validated_data.get(
                    "jetpack_version"
                ),
                jetson_version=provision_serializer.validated_data.get(
                    "jetson_version"
                ),
                device_public_key=provision_serializer.validated_data.get(
                    "measuring_instrument"
                ).get("device_public_key"),
                system_user_password=provision_serializer.validated_data.get(
                    "system_user_password"
                ),
                operation_mode=provision_serializer.validated_data.get(
                    "operation_mode"
                ),
                csr=provision_serializer.validated_data.get("csr"),
                teltonika_rms_info=provision_serializer.validated_data.get(
                    "teltonika_gateway"
                ),
                system_version=provision_serializer.validated_data.get(
                    "system_version"
                ),
                ui_version=provision_serializer.validated_data.get("ui_version"),
                detector_version=provision_serializer.validated_data.get(
                    "detector_version"
                ),
                tracking_version=provision_serializer.validated_data.get(
                    "tracking_version"
                ),
                counting_version=provision_serializer.validated_data.get(
                    "counting_version"
                ),
            )

        except MeasuringInstrumentProvisioningDataValidationError as pdve:
            raise ValidationError(pdve, code="invalid_provisioning_data")
        except MeasuringInstrumentTeltonikaOperationError as toe:
            raise TeltonikaOperationError(
                detail=toe, phase_error_code=toe.phase_error_code
            )
        configuration_serializer = ArgosInstrumentProvisionResponseSerializer(
            provision_result
        )
        headers = self.get_success_headers(configuration_serializer.data)

        return Response(
            configuration_serializer.data, status=status.HTTP_200_OK, headers=headers
        )

    @action(
        detail=False,
        methods=["delete"],
        url_name="argos-deprovision",
        url_path="(?P<serial>[^/.]+)/de-provision/argos",
        permission_classes=(
            [
                IsAuthenticatedUser,
                IsSuperUser,
            ]
        ),
    )
    def deprovision_argos(self, request, serial=None):
        measuring_instrument: MeasuringInstrument = self.get_object()
        try:
            measuring_instrument.deprovision()
        except ObjectDoesNotExist:
            pass
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(
        detail=True,
        methods=["post"],
        url_path="su-decrypt-key",
        url_name="superuser-decrypt-argos-key",
        permission_classes=(
            [
                IsAuthenticatedUser,
                IsSuperUser,
            ]
        ),
    )
    def decrypt_password(self, request, serial=None):
        """
        API action - Allow superusers of DataCollect organization
        to decrypt argos file password

        :param request: Request parameter (HTTPRequest-like)
        :param serial: Serial number of the device
        """
        measuring_instrument = self.get_object()
        measurement_key = request.data.get("key", None)
        measurement_signature = request.data.get("signature", None)
        if not measurement_key or not measurement_signature:
            return Response(status=status.HTTP_400_BAD_REQUEST)

        data = {
            "success": False,
        }
        try:
            decrypted_key_content = get_decrypted_key_data(
                measuring_instrument,
                measurement_key,
                measurement_signature,
                as_dict=True,
            )
        except ArgosBase64DecodeException as exc:
            logger.debug(exc)
            raise ValidationError(exc, code="base_64-decode_failed")
        except ArgosSignatureException as exc:
            logger.debug(exc)
            raise ValidationError(exc, code="unauthentic_signature")
        except ArgosDecryptException as exc:
            logger.debug(exc)
            raise ValidationError(exc, code="decrypt_error")
        else:
            data["success"] = True
            data.update(decrypted_key_content)
            response_status = status.HTTP_200_OK

        return Response(data, status=response_status)

    @swagger_auto_schema(
        request_body=InstrumentIPAddressRequestSerializer,
    )
    @action(
        detail=True,
        methods=["put"],
        url_name="set-wifi-ip-address",
        url_path="ip-address",
        permission_classes=[],
    )
    def set_wifi_ip_address(self, request, serial=None):
        serializer: InstrumentIPAddressRequestSerializer = self.get_serializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)
        signature = serializer.validated_data.get("signature")
        message = serializer.validated_data.get("message")

        try:
            instrument: MeasuringInstrument = self.get_object()
        except Http404 as exc:
            logger.warning(
                "Set wifi ip address: Measuring instrument %s does not exist.",
                serial,
                exc_info=exc,
            )
            raise AuthenticationFailed()

        if not instrument.is_provision_completed:
            logger.warning(
                "Set wifi ip address: Measuring instrument %s not provisioned.", serial
            )
            raise AuthenticationFailed()

        try:
            request_data = decrypt_and_verify_data(
                message,
                signature,
                instrument.device_public_key,
                instrument.server_private_key,
            )
        except ArgosDecryptException:
            logger.warning(
                "Set wifi ip address: Measuring instrument %s decryption failed.",
                serial,
            )
            raise AuthenticationFailed()

        request_serializer = InstrumentIPAddressRequestDataSerialier(
            data=json.loads(request_data)
        )
        request_serializer.is_valid()

        instrument_status = instrument.status
        instrument_status.external_wifi_ssid = request_serializer.validated_data.get(
            "network"
        )
        instrument_status.external_wifi_ip_address = (
            request_serializer.validated_data.get("ip")
        )
        instrument_status.save(
            update_fields=["external_wifi_ssid", "external_wifi_ip_address"]
        )

        return Response(status=status.HTTP_200_OK)

    @swagger_auto_schema(
        responses={200: ArgosInstrumentTeltonikaRMSInfoSerializer},
    )
    @action(
        detail=True,
        methods=["post"],
        url_name="create-rms-ui-connection",
        url_path="create-rms-ui-connection",
    )
    def create_rms_ui_connection(self, request, serial=None):
        instrument: MeasuringInstrument = self.get_object()

        try:
            instrument.create_rms_connection()
        except MeasuringInstrumentArgosMissingProvision as exc:
            raise Conflict(exc, code="missing_provision")
        except MeasuringInstrumentRMSNotArgosDevice as exc:
            raise Conflict(exc, code="not_argos_device")
        except MeasuringInstrumentRMSNotSupported as exc:
            raise Conflict(exc, code="not_mobile_online_device")
        except MeasuringInstrumentTeltonikaOperationError as toe:
            raise TeltonikaOperationError(
                detail=toe, phase_error_code=toe.phase_error_code
            )
        instrument.refresh_from_db()
        response_serializer = ArgosInstrumentTeltonikaRMSInfoSerializer(
            instance=instrument.status, context=self.get_serializer_context()
        )

        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED,
            headers=self.get_success_headers(response_serializer.data),
        )

    @action(
        detail=False,
        methods=["get"],
        permission_classes=[IsSuperUser],
        url_path="csv-export",
        url_name="csv-export",
    )
    def csv_export(self, request):
        output = StringIO()
        writer = csv.writer(output)

        base_query_set = MeasuringInstrument.objects.select_related(
            "owner__parent_distributor"
        ).annotate(
            owner__quota_balance=F("owner__max_quota") - F("owner__current_quota")
        )
        field_names = [
            "serial",
            "owner__name",
            "owner__parent_distributor__name",
            "owner__period_of_validity_start",
            "owner__period_of_validity_end",
            "postpaid_enabled",
            "owner__max_quota",
            "owner__current_quota",
            "owner__quota_balance",
            "flat_rate_start_date",
            "flat_rate_end_date",
        ]
        queryset = base_query_set.values(*field_names)

        header_names = [
            "serial",
            "organization",
            "distributor",
            "organization_period_of_validity_start",
            "organization_period_of_validity_end",
            "postpaid_enabled",
            "organization_max_quota",
            "organization_quota_used",
            "organization_quota_balance",
            "flat_rate_start_date",
            "flat_rate_end_date",
        ]
        writer.writerow(header_names)

        for obj in queryset:
            writer.writerow([obj[field] for field in field_names])

        csv_output = output.getvalue()
        output.close()

        # Random component (time.time()) in FQN is crucial to bypass CDN caching
        fqn = (
            f"measuring-instruments/exports/csv/{int(time.time())}/"
            f"measuring_instruments_{timezone.now().strftime('%Y%m%d%H%M%S')}.csv"
        )

        default_storage.save(fqn, ContentFile(csv_output.encode("utf-8"), fqn))

        file_url = request.build_absolute_uri(default_storage.url(fqn))
        return Response({"file_url": file_url}, status=status.HTTP_200_OK)


class MeasuringInstrumentNestedArgosConfigurationViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    mixins.DestroyModelMixin,
    GenericViewSet,
):
    """
    API endpoint that allows ARGOS configurations to be created or viewed
    for a measuring instrument.

    retrieve:
    Return the given ARGOS configuration for the measuring instrument.

    list:
    Return a list of all the existing ARGOS configurations for the measuring instrument.

    create:
    Create a new ARGOS configuration instance for the measuring instrument.
    """

    permission_classes = (IsAuthenticatedUser,)
    queryset = ArgosInstrumentConfiguration.objects.all()
    serializer_class = ArgosInstrumentConfigurationSerializer

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.measuring_instrument: typing.Optional[MeasuringInstrument] = None

    def get_permissions(self):
        if self.action == "destroy":
            self.permission_classes = [
                IsAuthenticatedUser,
                IsObjectCreator | IsSuperUser,
            ]

        return [permission_class() for permission_class in self.permission_classes]

    def get_serializer(self, *args, **kwargs):
        serializer = super().get_serializer(*args, **kwargs)
        instance_serializer = (
            serializer.child if hasattr(serializer, "child") else serializer
        )
        if (
            not self.request.user.organization.is_distributor
            and not self.request.user.is_superuser
        ):
            for (
                field_name
            ) in instance_serializer.Meta.distributor_or_super_user_only_fields:
                del instance_serializer.fields[field_name]
        if not self.request.user.is_superuser:
            for field_name in instance_serializer.Meta.super_user_only_fields:
                del instance_serializer.fields[field_name]
        return serializer

    def get_serializer_class(self):
        if self.action in (
            "retrieve",
            "list",
        ):
            return ArgosInstrumentConfigurationSerializerWithNestedCreator
        return super().get_serializer_class()

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        # assure authorization for measuring instrument resource
        self.measuring_instrument = MeasuringInstrumentViewSet(
            request=self.request,
            action="retrieve",
            lookup_url_kwarg="measuring_instrument_serial",
            kwargs={
                "measuring_instrument_serial": self.kwargs[
                    "measuring_instrument_serial"
                ]
            },
        ).get_object()

    def get_queryset(self):
        queryset = super().get_queryset()

        if getattr(self, "swagger_fake_view", False):
            return queryset.none()

        filter_kwargs = {
            "measuring_instrument": self.measuring_instrument,
        }
        if not self.request.user.is_superuser:
            filter_kwargs[
                "creator__organization_id"
            ] = self.request.user.organization.id

        queryset = queryset.filter(**filter_kwargs).select_related(
            "measuring_instrument", "creator"
        )

        if not self.request.auth:
            return queryset

        return queryset

    def perform_create(self, serializer):
        try:
            config = serializer.save(
                measuring_instrument=self.measuring_instrument,
                creator=self.request.user,
            )
        except MeasuringInstrumentArgosMissingProvision as exc:
            raise Conflict(exc, code="missing_provision")
        except MeasuringInstrumentConfigurationNotSupported as exc:
            raise Conflict(exc, code="not_supported")
        return config

    def perform_destroy(self, instance):
        instance.delete()
        instance.file.delete(save=False)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _download_config_file(self, config_file, name):
        response = FileResponse(
            config_file, content_type="application/json", as_attachment=True
        )
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        return response

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        config = self.perform_create(serializer)
        if int(request.query_params.get("download-file", False)):
            return self._download_config_file(config.file, config.file.name)
        headers = self.get_success_headers(serializer.data)
        return Response(
            serializer.data, status=status.HTTP_201_CREATED, headers=headers
        )


class MeasuringInstrumentNestedPatchViewSet(
    mixins.UpdateModelMixin, ReadOnlyModelViewSetExt
):
    """
    API endpoint that allows patches to be viewed for a measuring instrument.

    retrieve:
    Return the given patch for the measuring instrument.

    list:
    Return a list of all the existing patches for the measuring instrument.

    update:
    Set patch for measuring instrument.
    """

    permission_classes = (IsAuthenticatedUser,)
    permission_classes_map = {"update": [IsSuperUser]}
    http_method_names = ["get", "put"]
    queryset = MeasuringInstrumentPatch.objects.all()
    serializer_class = MeasuringInstrumentPatchSerializer
    serializer_classes = {
        "user": serializer_class_factory(
            MeasuringInstrumentPatchSerializer,
            name_suffix="User",
            exclude=[
                "new_system_user_password",
                "old_system_user_password",
                "system_user_passwords",
                "configuration_data",
            ],
        ),
    }
    lookup_field = "patch_id"
    filterset_fields = ["patch__level"]
    parser_classes = [FileUploadParser]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.measuring_instrument: typing.Optional[MeasuringInstrument] = None

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        # assure authorization for measuring instrument resource
        self.measuring_instrument = MeasuringInstrumentViewSet(
            request=self.request,
            action="retrieve",
            lookup_url_kwarg="measuring_instrument_serial",
            kwargs={
                "measuring_instrument_serial": self.kwargs[
                    "measuring_instrument_serial"
                ]
            },
        ).get_object()

    def get_queryset(self):
        queryset = super().get_queryset()

        if getattr(self, "swagger_fake_view", False):
            return queryset.none()

        queryset = queryset.filter(
            measuring_instrument=self.measuring_instrument
        ).select_related("patch")

        if not self.request.user.is_superuser:
            queryset = queryset.exclude(file="")

        return queryset

    @swagger_auto_schema(request_body=no_body)
    def update(self, request, *args, **kwargs):
        patch: Patch = get_object_or_404(
            Patch,
            instrument_type=self.measuring_instrument.instrument_type,
            id=self.kwargs.get("patch_id"),
        )
        file_obj = request.data.get("file", None)
        if not file_obj:
            return Response(status=status.HTTP_400_BAD_REQUEST)
        try:
            measuring_instrument_patch = patch.allocate_for_instrument(
                self.measuring_instrument, patch_file=file_obj
            )
        except SystemUpdateAllocateInstrumentTypeDoesNotMatch as exc:
            logger.debug(exc)
            raise ValidationError(exc, code="instrument_type_does_not_match")
        except SystemUpdateAllocateInstrumentVersionDoesNotMatch as exc:
            logger.debug(exc)
            raise ValidationError(exc, code="instrument_version_does_not_match")
        except SystemUpdateAllocateInstrumentNotProvisionedYet as exc:
            logger.debug(exc)
            raise ValidationError(exc, code="instrument_not_provisioned")

        return Response(self.get_serializer(measuring_instrument_patch).data)

    @action(
        detail=True,
        methods=["put"],
        url_path="confirm",
        url_name="confirm",
        permission_classes=(
            [
                IsSuperUser,
            ]
        ),
    )
    def confirm(self, request, *args, **kwargs):
        measuring_instrument_patch = self.get_object()
        try:
            measuring_instrument_patch.confirm()
        except PatchConfirmInstrumentNotProvisionedYet as exc:
            logger.debug(exc)
            raise ValidationError(exc, code="instrument_not_provisioned")
        except PatchConfirmInstrumentAlreadyConfirmed as exc:
            logger.debug(exc)
            raise ValidationError(exc, code="already_confirmed")
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeasuringInstrumentNestedUpdateViewSet(ReadOnlyModelViewSetExt):
    """
    API endpoint that allows updates to be viewed for a measuring instrument.

    retrieve:
    Return the given update for the measuring instrument.

    list:
    Return a list of all the existing updates for the measuring instrument.
    """

    permission_classes = (IsAuthenticatedUser,)
    http_method_names = ["get"]
    queryset = MeasuringInstrumentUpdate.objects.all()
    serializer_class = MeasuringInstrumentUpdateSerializer
    serializer_classes = {
        "user": serializer_class_factory(
            MeasuringInstrumentUpdateSerializer,
            name_suffix="User",
        ),
    }
    lookup_field = "update_id"
    filterset_fields = ["update__version"]
    parser_classes = [FileUploadParser]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.measuring_instrument: typing.Optional[MeasuringInstrument] = None

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        # assure authorization for measuring instrument resource
        self.measuring_instrument = MeasuringInstrumentViewSet(
            request=self.request,
            action="retrieve",
            lookup_url_kwarg="measuring_instrument_serial",
            kwargs={
                "measuring_instrument_serial": self.kwargs[
                    "measuring_instrument_serial"
                ]
            },
        ).get_object()

    def get_queryset(self):
        queryset = super().get_queryset()

        if getattr(self, "swagger_fake_view", False):
            return queryset.none()

        queryset = queryset.filter(
            measuring_instrument=self.measuring_instrument
        ).select_related("update")

        if not self.request.user.is_superuser:
            queryset = queryset.exclude(file="")

        return queryset


class UpdateAirGreenLocationApiView(APIView):
    """
    Start AirGreen measurement for a measuring instrument
    """

    permission_classes = (HasPermissions(["can_create_airgreen_measurement"]),)

    class InputSerializer(serializers.Serializer):
        coordinates = CoordinatesField()

    @swagger_auto_schema(request_body=InputSerializer)
    def post(self, request, serial):
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        measuring_instrument = get_object_or_404(
            MeasuringInstrument,
            instrument_type=AIR_GREEN_INSTRUMENT_TYPE,
            serial=serial,
        )

        AirGreenMeasurement.objects.get_or_create_for_measuring_instrument(
            measuring_instrument,
            measuring_site_kwargs={"download_address": True},
            **serializer.validated_data,
        )

        return Response(status=status.HTTP_200_OK)
