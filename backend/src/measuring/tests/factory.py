# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import datetime

import factory.fuzzy
from Crypto.PublicKey import RSA
from cryptography.hazmat.primitives import serialization
from django.contrib.gis.geos import Point
from django.utils import timezone
from factory import post_generation

from accounts.tests.factory import CustomerUserFactory
from measuring.configuration.provision import argos_provision
from measuring.data.tests.factory import (
    ArgosMeasurementObjectFactory,
    ArgosAnalysisTrackObjectFactory,
)
from measuring.importing.argos import ArgosTrackCountingConfig
from measuring.models import (
    Measurement,
    MeasuringSite,
    MeasuringInstrument,
    ArgosInstrumentConfiguration,
    ArgosInstrumentStatus,
    ArgosMeasurement,
    ArgosMeasurementUpload,
    ARGOS_OPERATION_MODE_MOBILE,
    AirGreenMeasurement,
)
from measuring.utils.datastructures import MeasuringObjectMultiDirection
from organizations.tests.factory import CustomerFactory

__all__ = [
    "MeasuringSiteFactory",
    "MeasuringInstrumentFactory",
    "MeasurementFactory",
    "ArgosMeasurementFactory",
    "ArgosInstrumentConfigurationFactory",
    "ArgosInstrumentStatusFactory",
    "AirGreenMeasurementFactory",
    "MeasuringInstrumentPatchFactory",
    "MeasuringInstrumentUpdateFactory",
]

from reporting.tests.factory import PdfReportFactory
from system.models import MeasuringInstrumentPatch, MeasuringInstrumentUpdate
from system.tests.factory import PatchFactory, UpdateFactory

from utils.encryption import generate_rsa_private_key

_LATITUDE_DECIMAL_DEGREES_MAX = 12.3456789
_LONGITUDE_DECIMAL_DEGREES_MAX = 123.4567890
_ELEVEN_METER_IN_DECIMAL_DEGREES = 0.0001


class MeasuringSiteFactory(factory.DjangoModelFactory):
    class Meta:
        model = MeasuringSite

    name = factory.Sequence(lambda n: "MeasuringSite{:04d}".format(n))
    coordinates = factory.Sequence(
        lambda n: Point(
            x=(10.566552 + n * _ELEVEN_METER_IN_DECIMAL_DEGREES)
            % _LONGITUDE_DECIMAL_DEGREES_MAX,
            y=(47.551506 + n * _ELEVEN_METER_IN_DECIMAL_DEGREES)
            % _LATITUDE_DECIMAL_DEGREES_MAX,
        )
    )
    creator = factory.SubFactory(CustomerUserFactory)
    owner = factory.SelfAttribute("creator.organization")
    static_map = factory.django.FileField()


class MeasuringInstrumentFactory(factory.DjangoModelFactory):
    class Meta:
        model = MeasuringInstrument

    serial = factory.Sequence(lambda n: "DEV{:04d}".format(n))
    owner = factory.SubFactory(CustomerFactory)

    @staticmethod
    def _validate_key(key):
        return RSA.import_key(key).export_key("PEM").decode("utf-8")

    @staticmethod
    def _get_key(kwargs, base_key_name):
        key = kwargs.get(base_key_name, None)
        if key is not None:
            return MeasuringInstrumentFactory._validate_key(key)

        key__from_file = kwargs.get(f"{base_key_name}__from_file", None)
        if key__from_file is not None:
            return MeasuringInstrumentFactory._validate_key(key__from_file.read())

        key__from_path = kwargs.get(f"{base_key_name}__from_path", None)
        if key__from_path is not None:
            with open(key__from_path, "r") as f:
                return MeasuringInstrumentFactory._validate_key(f.read())

        return None

    @staticmethod
    def _get_server_private_key(kwargs):
        return MeasuringInstrumentFactory._get_key(kwargs, "server_private_key")

    @staticmethod
    def _get_server_public_key(kwargs):
        return MeasuringInstrumentFactory._get_key(kwargs, "server_public_key")

    @staticmethod
    def _get_or_create_device_public_key(kwargs):
        device_public_key = MeasuringInstrumentFactory._get_key(
            kwargs, "device_public_key"
        )
        if device_public_key is not None:
            return device_public_key

        device_private_key = kwargs.get(f"device_public_key__from_private_key", None)
        if device_private_key is None:
            device_private_key = generate_rsa_private_key()

        return (
            device_private_key.public_key()
            .public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
            .decode("utf-8")
        )

    @staticmethod
    def _set_up_argos_provision(obj, **kwargs):
        server_public_key = MeasuringInstrumentFactory._get_server_public_key(kwargs)
        server_private_key = MeasuringInstrumentFactory._get_server_private_key(kwargs)
        assert (
            server_public_key is None
            and server_private_key is None
            or server_public_key is not None
            and server_private_key is not None
        ), "Either provide both `server_public_key` and `server_private_key` or none."
        argos_provision(
            system_user_password=kwargs.get("system_user_password", "test"),
            measuring_instrument=obj,
            jetpack_version=kwargs.get("jetpack_version", "0.0"),
            jetson_version=kwargs.get("jetson_version", "0.0"),
            device_public_key=MeasuringInstrumentFactory._get_or_create_device_public_key(
                kwargs
            ),
            operation_mode=kwargs.get("operation_mode", ARGOS_OPERATION_MODE_MOBILE),
            teltonika_rms_info=kwargs.get("teltonika_rms_info", None),
        )
        if server_public_key and server_private_key:
            obj.server_public_key = server_public_key
            obj.server_private_key = server_private_key
            obj.save(update_fields=["server_public_key", "server_private_key"])

    # noinspection PyMethodParameters
    @post_generation
    def set_up_provision(obj, create, extracted, **kwargs):
        if not extracted and not kwargs:
            return
        assert (
            create
        ), "`set_up_provision` post hook can only be used for strategy `create`."
        if obj.instrument_type == "argos":
            MeasuringInstrumentFactory._set_up_argos_provision(obj, **kwargs)


class MeasurementFactory(factory.DjangoModelFactory):
    class Meta:
        model = Measurement

    measuring_site = factory.SubFactory(
        MeasuringSiteFactory, creator=factory.SelfAttribute("..creator")
    )
    owner = factory.SelfAttribute("creator.organization")
    creator = factory.SubFactory(CustomerUserFactory)
    coordinates = factory.Maybe(
        "measuring_site",
        no_declaration=MeasuringSiteFactory.coordinates,
        yes_declaration=factory.SelfAttribute("measuring_site.coordinates"),
    )

    # noinspection PyUnusedLocal
    # noinspection PyMethodParameters
    @post_generation
    def reports(obj, create, extracted, **kwargs):
        if not create:
            return
        if not extracted:
            return
        PdfReportFactory.create_batch(size=extracted, measurement=obj)


# noinspection PyMethodParameters
class ArgosMeasurementFactory(MeasurementFactory):

    class Meta:
        model = ArgosMeasurement

    @post_generation
    def data_set(
        obj,
        create,
        extracted,
        tracks_count=10,
        measurement_span: datetime.timedelta = None,
        **kwargs,
    ):
        if not create:
            return
        if not extracted and not kwargs:
            return
        kwargs.setdefault(
            "data_start",
            timezone.now() - (measurement_span or datetime.timedelta(days=3)),
        )
        kwargs.setdefault("data_end", timezone.now())
        kwargs.setdefault("data_count", 0)
        kwargs.setdefault(
            "directions",
            (
                [
                    MeasuringObjectMultiDirection.N,
                    MeasuringObjectMultiDirection.S,
                    MeasuringObjectMultiDirection.W,
                    MeasuringObjectMultiDirection.E,
                ]
                if not kwargs.get("port_lines", None)
                else None
            ),
        )
        kwargs.setdefault("directions_valid", not bool(kwargs.get("port_lines", None)))
        measurement_objects = kwargs.pop("measurement_objects", None)
        measurement_records = kwargs.pop("measurement_records", None)
        data_set = obj.create_data_set(**kwargs)
        if measurement_records:
            data_set.update_data_from_measurement_records(measurement_records)
        elif measurement_objects:
            data_set.update_data_from_measurement_objects(measurement_objects)
        elif data_set.data_count:
            ArgosMeasurementObjectFactory.create_batch(
                size=data_set.data_count, data_set=data_set
            )

        if tracks_count:
            ArgosAnalysisTrackObjectFactory.create_batch(
                size=tracks_count, data_set=data_set
            )

    @post_generation
    def upload(obj, create, extracted, **kwargs):

        if not create:
            return
        if not extracted and not kwargs:
            return
        if obj.data_set.data_source_type != ArgosMeasurementUpload.DATA_SOURCE_TYPE:
            assert (
                f"Can not set `{ArgosMeasurementUpload.__name__}` instance "
                f"because data set source type is {obj.data_source_type}."
            )
            return
        ArgosMeasurementUploadFactory(data_set=obj.data_set, **kwargs)


class ArgosInstrumentConfigurationFactory(factory.DjangoModelFactory):
    class Meta:
        model = ArgosInstrumentConfiguration

    measuring_instrument = factory.SubFactory(
        MeasuringInstrumentFactory, instrument_type="argos"
    )
    creator = factory.SubFactory(CustomerUserFactory)


class ArgosInstrumentStatusFactory(factory.DjangoModelFactory):
    class Meta:
        model = ArgosInstrumentStatus

    measuring_instrument = factory.SubFactory(
        MeasuringInstrumentFactory, instrument_type="argos"
    )


class MeasuringInstrumentPatchFactory(factory.DjangoModelFactory):
    class Meta:
        model = MeasuringInstrumentPatch

    measuring_instrument = factory.SubFactory(MeasuringInstrumentFactory)
    patch = factory.SubFactory(PatchFactory)
    file = factory.django.FileField()


class MeasuringInstrumentUpdateFactory(factory.DjangoModelFactory):
    class Meta:
        model = MeasuringInstrumentUpdate

    measuring_instrument = factory.SubFactory(MeasuringInstrumentFactory)
    update = factory.SubFactory(UpdateFactory)
    file = factory.django.FileField()


class ArgosMeasurementUploadFactory(factory.DjangoModelFactory):
    class Meta:
        model = ArgosMeasurementUpload

    measuring_instrument = factory.Maybe(
        "data_set.measuring_instrument",
        no_declaration=factory.SubFactory(
            MeasuringInstrumentFactory,
            instrument_type="argos",
            owner=factory.SelfAttribute("..creator.organization"),
        ),
        yes_declaration=factory.SelfAttribute("data_set.measuring_instrument"),
    )
    creator = factory.SelfAttribute("data_set.measurement.creator")
    measurement_time = factory.LazyAttribute(
        lambda m: timezone.now() - datetime.timedelta(days=3)
    )
    tracking_results_file = factory.django.FileField(filename="mot_results.csv")
    counting_results_file = factory.django.FileField(filename="track_counting_info.txt")
    configuration_file = factory.django.FileField(filename="configuration.xml")
    # noinspection PyArgumentList
    configuration_parsed = ArgosTrackCountingConfig()
    zip_password = (
        "vwentrmykgziqhqezoajhagprbtfmabklnpfsdjpgfdkpcnmfmwmjsfpfnankwzi"
        "urvlvyhdvqphjqnoigxgkuqzkqjfljvbdttpdyishwpytvuvfwnxvkpdquqdxjwt"
    )


class AirGreenMeasurementFactory(MeasurementFactory):
    class Meta:
        model = AirGreenMeasurement

    # noinspection PyMethodParameters
    @post_generation
    def data_set(obj, create, extracted, **kwargs):
        if not create:
            return
        if not extracted and not kwargs:
            return
        obj.create_data_set(**kwargs)
