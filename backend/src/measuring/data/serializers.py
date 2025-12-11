# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

from abc import ABCMeta, abstractmethod

from django.core.validators import MaxLengthValidator
from django.utils.translation import gettext_lazy as _
from more_itertools import unique_everseen
from rest_framework import serializers
from rest_framework.fields import MultipleChoiceField

from measuring.data.models import ArgosAnalysisTrackObject
from measuring.serializer_fields import ArgosAnalysisTrackField
from measuring.utils.datastructures import (
    MeasuringObjectMultiDirection,
    MeasuringObjectVehicleClass,
)
from measuring.utils.serializer import QueryParameterSerializerWithStartEndMixin

__all__ = [
    "MeasuringObjectVehicleClassField",
    "MeasuringObjectMultiDirectionField",
    "ArgosAnalysisTrackObjectGETQuerySerializer",
    "ArgosAnalysisTrackObjectSerializer",
]


class MeasuringObjectBaseEnumField(serializers.MultipleChoiceField, metaclass=ABCMeta):
    default_error_messages = {
        "invalid_choice": _('"{input}" is not a valid choice.'),
        "not_a_list": _('Expected a list of items but got type "{input_type}".'),
        "empty": _("This selection may not be empty."),
        "max_length": _("Ensure this field has no more than {max_length} elements."),
    }

    def __init__(self, **kwargs):
        kwargs["choices"] = [c for c in self._enum_class]
        self.max_length = kwargs.pop("max_length", None)
        super().__init__(**kwargs)
        if self.max_length is not None and self.max_length < len(self._enum_class):
            message = self.error_messages["max_length"].format(
                max_length=self.max_length
            )
            self.validators.append(MaxLengthValidator(self.max_length, message=message))

    @property
    @abstractmethod
    def _enum_class(self):
        pass

    def to_internal_value(self, data):
        super().to_internal_value(data)
        # Workaround https://github.com/encode/django-rest-framework/issues/3944
        # MultipleChoiceField does not preserve ordering.
        return list(
            unique_everseen(
                self._enum_class(
                    super(MultipleChoiceField, self).to_internal_value(value)
                )
                for value in data
            )
        )


class MeasuringObjectVehicleClassField(MeasuringObjectBaseEnumField):
    @property
    def _enum_class(self):
        return MeasuringObjectVehicleClass


class MeasuringObjectMultiDirectionField(MeasuringObjectBaseEnumField):
    @property
    def _enum_class(self):
        return MeasuringObjectMultiDirection


class ArgosAnalysisTrackObjectSerializer(serializers.ModelSerializer):
    track_data = ArgosAnalysisTrackField()

    class Meta:
        model = ArgosAnalysisTrackObject
        fields = [
            "event_sequence",
            "track_id",
            "start_timestamp",
            "end_timestamp",
            "vehicle_class",
            "track_data",
        ]


class ArgosAnalysisTrackObjectGETQuerySerializer(
    QueryParameterSerializerWithStartEndMixin
):
    start = serializers.DateTimeField(write_only=True, allow_null=True, required=False)
    end = serializers.DateTimeField(write_only=True, allow_null=True, required=False)
    vehicle_classes = MeasuringObjectVehicleClassField(
        write_only=True,
        allow_null=True,
        required=False,
        default=MeasuringObjectVehicleClass.all_without_groups,
    )

    def get_vehicle_classes_from_query_params(self, params):
        return params.getlist("vehicle_classes")
