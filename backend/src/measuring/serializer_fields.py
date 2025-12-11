# -*- coding: utf-8 -*-

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from measuring.importing.argos import (
    ArgosDistance,
    ArgosDrawnLine,
    ArgosEnvelope,
    ArgosPolygon,
    ArgosPortLine,
    ArgosTrackCountingConfig,
)
from measuring.utils.argos.datastructures import ArgosODFilter
from measuring.utils.datastructures import (
    ArgosAnalysisTrack,
    ArgosMeasurementTimeline,
    CurrencyCode,
    InstrumentTeltonikaRMSInfo,
    MeasuringObjectMultiDirection,
    VehicleGroup,
)
from utils.drf.fields import DataClassJsonField


class MeasurementHyperlinkedIdentityField(serializers.HyperlinkedIdentityField):
    view_name = "measuring:{instrument_type}-measurement-detail"

    def __init__(self, **kwargs):
        super().__init__(view_name=self.view_name, **kwargs)

    def get_url(self, obj, view_name, request, format):
        return super().get_url(
            obj, view_name.format(instrument_type=obj.instrument_type), request, format
        )


class DirectionDictField(serializers.DictField):
    """DictField that use `MeasuringObjectMultiDirection` values as keys"""

    default_error_messages = {
        **serializers.DictField.default_error_messages,
        "invalid_key": _('"{key_value}" is not a valid direction.'),
        "missing_keys": _("Please provide all directions."),
    }

    def __init__(self, require_all_keys=False, *args, **kwargs):
        self.require_all_keys = require_all_keys
        super().__init__(*args, **kwargs)

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        # `utils.drf.parsers.CamelCaseJSONParser` lowers the keys
        # so we have to ensure the keys are uppercase
        clean_value = {}
        for k, v in value.items():
            try:
                clean_value[MeasuringObjectMultiDirection(k.upper())] = v
            except ValueError:
                self.fail("invalid_key", key_value=k)

        if self.require_all_keys:
            if set(clean_value.keys()) != set(MeasuringObjectMultiDirection):
                self.fail("missing_keys")
        return clean_value


class DirectionField(serializers.ChoiceField):
    """Choice field with `MeasuringObjectMultiDirection` enum definitions as choices"""

    def __init__(self, **kwargs):
        super().__init__(
            choices=[str(c) for c in MeasuringObjectMultiDirection], **kwargs
        )

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        try:
            return MeasuringObjectMultiDirection(value)
        except ValueError:
            self.fail("invalid_choice", input=data)


class ArgosPortLineField(DataClassJsonField):
    """Serializer field for `ArgosPortLine`"""

    data_class = ArgosPortLine
    data_class_error_messages = {"invalid": _("Invalid port line.")}


class ArgosPolygonField(DataClassJsonField):
    data_class = ArgosPolygon
    data_class_error_messages = {"invalid": _("Invalid polygon.")}


class ArgosDistanceField(DataClassJsonField):
    """Serializer field for `ArgosPortLine`"""

    data_class = ArgosDistance
    data_class_error_messages = {"invalid": _("Invalid distance object.")}


class ArgosODFilterField(DataClassJsonField):
    """Serializer field for `ArgosODFilter`"""

    data_class = ArgosODFilter
    data_class_error_messages = {"invalid": _("Invalid filter object.")}


class ArgosDrawnLineField(DataClassJsonField):
    """Serializer field for `ArgosDrawnLine`"""

    data_class = ArgosDrawnLine
    data_class_error_messages = {"invalid": _("Invalid line object.")}


class VehicleGroupField(DataClassJsonField):
    """Serializer field for `VehicleGroup`"""

    data_class = VehicleGroup
    data_class_error_messages = {"invalid": _("Invalid vehicle group.")}


class ArgosMeasurementConfigurationParsedField(DataClassJsonField):
    """Serializer field for `ConfigurationParsed` in ArgosMeasurementUpload"""

    data_class = ArgosTrackCountingConfig
    data_class_error_messages = {}


class MeasuringInstrumentTeltonikaRMSInfoField(DataClassJsonField):
    """Serializer field for `teltonika_rms_info` in MeasuringInstrument"""

    data_class = InstrumentTeltonikaRMSInfo
    data_class_error_messages = {"invalid": _("Teltonika gateway information invalid")}


class ArgosFileEnvelopeField(DataClassJsonField):
    """Serializer field for `teltonika_rms_info` in MeasuringInstrument"""

    data_class = ArgosEnvelope
    data_class_error_messages = {"invalid": _("Envelope is invalid")}


class ArgosMeasurementTimelineField(DataClassJsonField):
    """Serializer field for `teltonika_rms_info` in MeasuringInstrument"""

    data_class = ArgosMeasurementTimeline
    data_class_error_messages = {"invalid": _("Timeline is invalid")}


class ArgosAnalysisTrackField(DataClassJsonField):
    data_class = ArgosAnalysisTrack
    data_class_error_messages = {"invalid": _("Track is invalid")}


class CurrencyCodeField(serializers.ChoiceField):
    """Choice field with `MeasuringObjectMultiDirection` enum definitions as choices"""

    def __init__(self, **kwargs):
        super().__init__(choices=[str(code) for code in CurrencyCode], **kwargs)

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        try:
            return CurrencyCode(value)
        except ValueError:
            self.fail(_("invalid_choice"), input=data)
