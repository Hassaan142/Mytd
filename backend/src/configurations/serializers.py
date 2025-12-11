# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from contextlib import contextmanager

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers
from rest_framework.fields import CurrentUserDefault

from accounts.serializers import UserHyperlinkedRelatedField
from configurations.models import Configuration, ConfigurationSpeedInterval
from measuring.serializer_fields import VehicleGroupField
from measuring.utils.datastructures import MeasuringObjectVehicleClass
from utils.drf.fields import NoKwargsHyperlinkedIdentityField


class NestedConfigurationDayTimePhasesSerializer(serializers.ModelSerializer):

    class Meta:
        model = Configuration
        fields = (
            'morning', 'afternoon', 'evening', 'night',
        )

    def _validate_time_intervals(self, attrs):
        morning_time_interval = attrs.get('day_times_morning', None)
        afternoon_time_interval = attrs.get('day_times_afternoon', None)
        evening_time_interval = attrs.get('day_times_evening', None)
        night_time_interval = attrs.get('day_times_night', None)
        day_times_intervals = [
            morning_time_interval,
            afternoon_time_interval,
            evening_time_interval,
            night_time_interval
        ]
        if not all(day_times_intervals):
            return

        if afternoon_time_interval[0] < morning_time_interval[1]:
            raise serializers.ValidationError(_('Afternoon should begin after morning.'))
        if evening_time_interval[0] < afternoon_time_interval[1]:
            raise serializers.ValidationError(_('Evening should begin after afternoon.'))
        if night_time_interval[0] < evening_time_interval[1]:
            raise serializers.ValidationError(_('Night should begin after evening.'))
        if night_time_interval[1] > morning_time_interval[0]:
            raise serializers.ValidationError(_('Night should end before morning.'))

    def validate(self, attrs):
        self._validate_time_intervals(attrs)
        return attrs

    def build_field(self, field_name, info, model_class, nested_depth):
        """
        Return a two tuple of (cls, kwargs) to build a serializer field with.
        """
        field_class, field_kwargs = self.build_standard_field(
            field_name, info.fields_and_pk['day_times_' + field_name])
        field_kwargs['source'] = 'day_times_' + field_name
        return field_class, field_kwargs


class NestedConfigurationSpeedIntervalsSerializer(serializers.ModelSerializer):

    class Meta:
        model = ConfigurationSpeedInterval
        fields = (
            'order', 'name', 'start', 'end'
        )

    def validate(self, attrs):
        attrs = self._validate_start_lte_end(attrs)
        return attrs

    def _validate_start_lte_end(self, attrs):
        start = attrs.get('start', None)
        end = attrs.get('end', None)
        if start > end:
            raise serializers.ValidationError(
                _('End should be greater than or equal to start.'),
                code='start_gt_end'
        )
        return attrs


class ConfigurationSerializer(serializers.HyperlinkedModelSerializer):
    url = NoKwargsHyperlinkedIdentityField('configurations:configuration-detail')
    user = UserHyperlinkedRelatedField(default=CurrentUserDefault(), read_only=True)
    day_times = NestedConfigurationDayTimePhasesSerializer(source='*', required=False)
    speed_intervals = NestedConfigurationSpeedIntervalsSerializer(many=True, required=False)
    vehicle_groups = serializers.DictField(child=VehicleGroupField())

    @contextmanager
    def _force_speed_intervals_validation(self):
        # workaround for https://github.com/encode/django-rest-framework/issues/3386
        self.fields['speed_intervals'].parent = None
        yield
        self.fields['speed_intervals'].parent = self

    def to_internal_value(self, *args, **kwargs):
        with self._force_speed_intervals_validation():
            return super(ConfigurationSerializer, self).to_internal_value(*args, **kwargs)

    def create(self, validated_data):
        # TODO-H: BUG MYTD2-387
        speed_intervals = validated_data.pop('speed_intervals', None)
        instance = Configuration.objects.create(**validated_data)
        if speed_intervals:
            instance.create_speed_intervals(speed_intervals)
        return instance

    def update(self, instance, validated_data):
        # TODO-H: BUG MYTD2-387
        speed_intervals = validated_data.pop('speed_intervals', None)
        instance = super().update(instance, validated_data)
        instance.clear_speed_intervals()
        if speed_intervals:
            instance.create_speed_intervals(speed_intervals)
        return instance

    def validate_vehicle_groups(self, value):
        try:
            vehicle_groups = set(MeasuringObjectVehicleClass(vc.upper()) for vc in value.keys())
        except ValueError:
            pass
        else:
            if len(vehicle_groups - set(MeasuringObjectVehicleClass.groups_only)) == 0:
                return value

        raise serializers.ValidationError(
            "Keys are not valid vehicle group ids.", code="invalid_keys"
        )

    class Meta:
        model = Configuration
        fields = (
            "url",
            "user",
            "day_times",
            "speed_intervals",
            "percentiles",
            "speed_metric",
            "vehicle_groups",
        )
