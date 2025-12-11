# -*- coding: utf-8 -*-
from __future__ import annotations

import logging
import typing
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from dataclasses import dataclass
from django.conf import settings
from django.db import transaction

from measuring.configuration.exceptions import (
    MeasuringInstrumentProvisioningDataValidationError,
)
from measuring.configuration.teltonika import TeltonikaClient
from measuring.models import MeasuringInstrument, ArgosInstrumentStatus
from measuring.utils.datastructures import (
    InstrumentTeltonikaRMSInfo,
    ArgosMeasuringInstrumentOperationMode,
)
from utils.aws.credentials import aws_secrets_manager_get_or_create_secret
from utils.aws.iot import IoTClient, IotCertificate
from utils.general import select_latest_version

logger = logging.getLogger(__name__)


@dataclass
class ArgosProvisionResult:
    measuring_instrument: MeasuringInstrument
    argos_instrument_status: ArgosInstrumentStatus
    http_ssl_cert: str
    http_ssl_private_key: str
    aws_iot_cert: typing.Optional[IotCertificate]


@transaction.atomic
def argos_provision(
    measuring_instrument: MeasuringInstrument,
    jetpack_version,
    jetson_version,
    device_public_key,
    system_user_password,
    system_version=None,
    ui_version=None,
    detector_version=None,
    tracking_version=None,
    counting_version=None,
    operation_mode=None,
    csr=None,
    teltonika_rms_info: InstrumentTeltonikaRMSInfo = None,
):
    # This is being done in transaction.atomic. The database deletion may be reversed but if the device is
    #  unregistered from teltonika and the provision fails, the device will remain unregistered.
    # TODO: Deal with this if this is a critical usecase
    measuring_instrument.deprovision()

    instrument_status_kwargs = {
        "measuring_instrument": measuring_instrument,
        "jetpack_version": jetpack_version,
        "jetson_version": jetson_version,
        "system_user_password": system_user_password,
        "ui_version": ui_version,
        "detector_version": detector_version,
        "tracking_version": tracking_version,
        "counting_version": counting_version,
    }
    if operation_mode:
        instrument_status_kwargs["operation_mode"] = operation_mode
        if operation_mode in [
            ArgosMeasuringInstrumentOperationMode.MOBILE_ONLINE.value,
            ArgosMeasuringInstrumentOperationMode.NEAR_REAL_TIME.value,
            ArgosMeasuringInstrumentOperationMode.MOBILE_LTE_MYTD.value,
        ]:
            if not teltonika_rms_info:
                raise MeasuringInstrumentProvisioningDataValidationError(
                    f"Mobile-Online mode is selected for device but teltonika_rms_info is not "
                    f"provided."
                )
            # Initiate device in Teltonika RMS
            if not settings.IGNORE_TELTONIKA_RMS_INFO_DURING_PROVISION:
                teltonika_rms_info.rms_device_id = (
                    TeltonikaClient().register_device_with_rms(teltonika_rms_info)
                )
            else:
                teltonika_rms_info.rms_device_id = "-1"
            instrument_status_kwargs["teltonika_rms_info"] = teltonika_rms_info
        if operation_mode == ArgosMeasuringInstrumentOperationMode.NEAR_REAL_TIME.value:
            if not csr:
                raise MeasuringInstrumentProvisioningDataValidationError(
                    f"Near-realtime mode is selected for device but csr is not "
                    f"provided."
                )
        elif operation_mode == ArgosMeasuringInstrumentOperationMode.MOBILE_LTE_MYTD.value:
            if not csr:
                raise MeasuringInstrumentProvisioningDataValidationError(
                    f"Mobile mytd LTE mode is selected for device but csr is not "
                    f"provided."
                )

    instrument_status = ArgosInstrumentStatus.objects.create(**instrument_status_kwargs)

    measuring_instrument.update_version(system_version)

    # Second update the measuring instrument and generate new keys
    measuring_instrument.device_public_key = device_public_key
    private_key = rsa.generate_private_key(
        public_exponent=65537, key_size=2048, backend=default_backend()
    )
    public_key = private_key.public_key()
    # Set private RSA key for the Provision
    measuring_instrument.server_private_key = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    # Set public RSA key for the Provision
    measuring_instrument.server_public_key = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")

    measuring_instrument.save()

    http_cert_data = get_argos_http_ssl_cert_data()

    aws_iot_cert = aws_iot_register_if_enabled(csr, measuring_instrument)

    measuring_instrument.clear_updates()

    return ArgosProvisionResult(
        measuring_instrument=measuring_instrument,
        argos_instrument_status=instrument_status,
        http_ssl_cert=http_cert_data["cert"],
        http_ssl_private_key=http_cert_data["private_key"],
        aws_iot_cert=aws_iot_cert,
    )


def get_argos_http_ssl_cert_data():
    if not settings.AWS_SECRET_ARGOS_UI_SSL_CERT:
        return settings.ARGOS_UI_DEFAULT_SSL_CERT

    return aws_secrets_manager_get_or_create_secret(
        settings.AWS_SECRET_ARGOS_UI_SSL_CERT,
        default=settings.ARGOS_UI_DEFAULT_SSL_CERT,
        json_value=True,
    )


def aws_iot_register_if_enabled(
    csr: str, measuring_instrument: MeasuringInstrument
) -> typing.Optional[IotCertificate]:
    if not csr:
        return

    if not settings.AWS_IOT_THING_CRUD_ACTIONS_ENABLED:
        logger.warning(
            "AWS IoT certificate signing request passed during provisioning but "
            "setting `AWS_IOT_THING_CRUD_ACTIONS_ENABLED` is false."
        )
        return

    return aws_iot_register(
        measuring_instrument.instrument_type, measuring_instrument.serial, csr
    )


def aws_iot_register(
    instrument_type: str,
    serial: str,
    csr: str,
    use_existing_cert: typing.Optional[bool] = None,
    revoke_existing_certs: typing.Optional[bool] = None,
) -> IotCertificate:
    if use_existing_cert is None:
        use_existing_cert = (
            settings.AWS_IOT_USE_EXISTING_CERTIFICATE_ON_DEVICE_PROVISIONING
        )
    if revoke_existing_certs is None:
        revoke_existing_certs = (
            settings.AWS_IOT_REVOKE_EXISTING_CERTIFICATE_ON_DEVICE_PROVISIONING
        )
    assert (
        use_existing_cert ^ revoke_existing_certs
    ), "Both use_existing_cert and revoke_existing_certs cannot be True."
    client = IoTClient()
    thing_type = client.get_thing_type(instrument_type.upper())
    thing_group = client.get_thing_group(instrument_type.upper())
    thing = client.create_thing(
        serial,
        thing_type,
        thing_group,
        {
            "serial": serial,
            "environment": settings.ENVIRONMENT,
        },
    )

    if use_existing_cert:
        cert = client.get_latest_active_certificate_for_thing(thing)
        if cert is not None:
            return cert

    if revoke_existing_certs:
        client.revoke_certificates_for_thing(thing)

    return client.create_certificate_for_thing(thing, csr)
