# -*- coding: utf-8 -*-
from __future__ import annotations

from django.db import models
from django.utils.translation import gettext_lazy as _

from measuring.importing.argos import (
    ArgosDistance,
    ArgosPolygon,
    ArgosPortLine,
    ArgosTrackCountingConfig,
)
from measuring.utils.argos.datastructures import ArgosODFilter
from measuring.utils.datastructures import (
    ArgosAnalysisTrack,
    ArgosPermanentImportProcessingStage,
    CurrencyCode,
    InstrumentTeltonikaRMSInfo,
    KinesisDataEntry,
    MeasuringObjectMultiDirection,
    MeasuringObjectVehicleClass,
)
from utils.django.fields import DataClassJsonField, DjangoEnumField

__all__ = [
    "MeasuringObjectDirectionsField",
    "MeasuringObjectVehicleClassField",
    "ArgosPortLineField",
    "ArgosDistanceField",
    "ArgosODFilterField",
    "ArgosPolygonField",
    "ArgosTrackCountingConfigField",
    "MeasuringObjectQualifierField",
    "MeasuringInstrumentTeltonikaRMSInfoField",
    "get_measuring_instrument_field",
    "get_billing_rate_per_hour_field",
    "get_measuring_site_field",
    "get_billing_currency_code_field",
    "KinesisDataEntryField",
    "ArgosPermanentImportProcessingStageField",
]


class MeasuringObjectDirectionsField(DjangoEnumField):
    """
    IntegerField that returns the direction as
    `MeasuringObjectMultiDirection` object
    """

    enum_class = MeasuringObjectMultiDirection
    directions = [d for d in MeasuringObjectMultiDirection]


class MeasuringObjectVehicleClassField(DjangoEnumField):
    """
    IntegerField that returns the vehicle class as
    `MeasuringObjectVehicleClass` object
    """

    enum_class = MeasuringObjectVehicleClass
    vehicle_classes = [d for d in MeasuringObjectVehicleClass]


class CurrencyCodeField(DjangoEnumField):
    enum_class = CurrencyCode
    currency_codes = [code for code in CurrencyCode]


class ArgosPermanentImportProcessingStageField(DjangoEnumField):
    enum_class = ArgosPermanentImportProcessingStage
    processing_stages = [stage for stage in ArgosPermanentImportProcessingStage]


class ArgosPortLineField(DataClassJsonField):
    data_class = ArgosPortLine


class ArgosDistanceField(DataClassJsonField):
    data_class = ArgosDistance


class ArgosTrackCountingConfigField(DataClassJsonField):
    data_class = ArgosTrackCountingConfig


class ArgosODFilterField(DataClassJsonField):
    data_class = ArgosODFilter


class MeasuringObjectQualifierField(models.SmallIntegerField):
    # noinspection PyMethodMayBeStatic,PyUnusedLocal
    def from_db_value(self, value, expression, connection):
        if value is None:
            return value
        return value / 1000.0

    def to_python(self, value):
        if isinstance(value, float):
            return value

        if value is None:
            return value

        return value / 1000.0

    def get_prep_value(self, value):
        if value is None:
            return value
        return int(round(value * 1000))


class ArgosPolygonField(DataClassJsonField):
    data_class = ArgosPolygon


class MeasuringInstrumentTeltonikaRMSInfoField(DataClassJsonField):
    """Django Model field for `teltonika_rms_info` in MeasuringInstrument"""

    data_class = InstrumentTeltonikaRMSInfo


class KinesisDataEntryField(DataClassJsonField):
    """Django Model field for `KinesisDataEntry` received from Argos Kinesis Consumer"""

    data_class = KinesisDataEntry


class ArgosAnalysisTrackField(DataClassJsonField):
    """
    Django Model field for `ArgosAnalysisTrack` extracted from tracking results file
    """

    data_class = ArgosAnalysisTrack


def get_measuring_instrument_field(
    related_name="+",
    on_delete=models.PROTECT,
    many=False,
    null=False,
    force_primary_key=None,
):
    field = models.ForeignKey if many else models.OneToOneField
    return field(
        "measuring.MeasuringInstrument",
        verbose_name=_("Measuring Instrument"),
        on_delete=on_delete,
        primary_key=force_primary_key if force_primary_key is not None else not many,
        related_name=related_name,
        null=null,
    )


def get_billing_rate_per_hour_field(null=False, **kwargs) -> models.DecimalField:
    return models.DecimalField(
        _("Postpaid Price Per Hour"),
        max_digits=6,
        decimal_places=2,
        null=null,
        default=None,
        **kwargs,
    )


def get_measuring_site_field(
    null=False, on_delete=models.PROTECT, related_name="measurements"
):
    return models.ForeignKey(
        "measuring.MeasuringSite",
        on_delete=on_delete,
        related_name=related_name,
        null=null,
    )


def get_billing_currency_code_field() -> CurrencyCodeField:
    return CurrencyCodeField(
        verbose_name=_("Postpaid Currency"),
        choices=[
            (
                CurrencyCode.EURO,
                _("Euro"),
            ),
            (
                CurrencyCode.UNITED_STATES_DOLLAR,
                _("United States Dollar"),
            ),
            (
                CurrencyCode.CANADIAN_DOLLAR,
                _("Canadian Dollar"),
            ),
            (
                CurrencyCode.MEXICAN_PESO,
                _("Mexican Peso"),
            ),
            (
                CurrencyCode.BRITISH_POUND,
                _("British Pount Sterling"),
            ),
        ],
        default=CurrencyCode.EURO,
        validators=[],
    )
