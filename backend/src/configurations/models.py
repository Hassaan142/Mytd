# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import datetime
from enum import Enum
from typing import Any

from django.contrib.postgres.fields import ArrayField
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Max
from django.utils.translation import gettext_lazy as _

from configurations.managers import ConfigurationManager
from measuring.utils.datastructures import MeasuringObjectVehicleClass, VehicleGroup
from utils.django.validators import UniqueValuesValidator

SPEED_METRIC_KMH = "km/h"
SPEED_METRIC_MPH = "mph"
SPEED_METRIC_CHOICES = (
    (
        SPEED_METRIC_KMH,
        "Kilometers per hour",
    ),
    (
        SPEED_METRIC_MPH,
        "Miles per hour",
    ),
)


class DayTimes(str, Enum):
    MORNING = "morning"
    AFTERNOON = "afternoon"
    EVENING = "evening"
    NIGHT = "night"


def _day_times_morning_def():
    return [datetime.time(5), datetime.time(12)]


def _day_times_afternoon_def():
    return [datetime.time(12), datetime.time(17)]


def _day_times_evening_def():
    return [datetime.time(17), datetime.time(21)]


def _day_times_night_def():
    return [datetime.time(21), datetime.time(5)]


def _percentiles_def():
    return [15, 50, 85]


class Configuration(models.Model):
    """
    Configuration for a user
    """

    user = models.OneToOneField(
        "accounts.User", on_delete=models.CASCADE, related_name="configuration"
    )

    # day times
    day_times_morning = ArrayField(
        models.TimeField(),
        size=2,
        verbose_name=_("Time frame morning"),
        default=_day_times_morning_def,
    )
    day_times_afternoon = ArrayField(
        models.TimeField(),
        size=2,
        verbose_name=_("Time frame afternoon"),
        default=_day_times_afternoon_def,
    )
    day_times_evening = ArrayField(
        models.TimeField(),
        size=2,
        verbose_name=_("Time frame evening"),
        default=_day_times_evening_def,
    )
    day_times_night = ArrayField(
        models.TimeField(),
        size=2,
        verbose_name=_("Time frame night"),
        default=_day_times_night_def,
    )
    vehicle_group1_name = models.CharField(
        f"{_('Vehicle Group')} 1 {_('Name')}", max_length=30, blank=True
    )
    vehicle_group1 = ArrayField(
        models.PositiveIntegerField(blank=True),
        size=10,
        verbose_name=f"{_('Vehicle Group')} 1",
        default=list,
    )
    vehicle_group2_name = models.CharField(
        f"{_('Vehicle Group')} 2 {_('Name')}", max_length=30, blank=True
    )
    vehicle_group2 = ArrayField(
        models.PositiveIntegerField(blank=True),
        size=10,
        verbose_name=f"{_('Vehicle Group')} 2",
        default=list,
    )
    vehicle_group3_name = models.CharField(
        f"{_('Vehicle Group')} 3 {_('Name')}", max_length=30, blank=True
    )
    vehicle_group3 = ArrayField(
        models.PositiveIntegerField(blank=True),
        size=10,
        verbose_name=f"{_('Vehicle Group')} 3",
        default=list,
    )
    # user defined speed percentiles
    percentiles = ArrayField(
        models.PositiveSmallIntegerField(
            validators=[
                MaxValueValidator(99),
                MinValueValidator(1),
            ]
        ),
        size=5,
        validators=[UniqueValuesValidator()],
        default=_percentiles_def,
    )
    speed_metric = models.CharField(
        verbose_name=_("Speed metric"),
        max_length=4,
        choices=SPEED_METRIC_CHOICES,
        default=SPEED_METRIC_KMH,
    )

    @property
    def speed_intervals_dict(self):
        return {i.name: [i.start, i.end] for i in self.speed_intervals.all()}

    class Meta:
        verbose_name = _("Configuration")
        verbose_name_plural = _("Configurations")

    objects = ConfigurationManager()

    def __str__(self):
        return str(self.user)

    @property
    def day_times(
        self,
    ) -> dict[DayTimes, tuple[Any]]:
        return {
            DayTimes.MORNING: tuple(self.day_times_morning),
            DayTimes.AFTERNOON: tuple(self.day_times_afternoon),
            DayTimes.EVENING: tuple(self.day_times_evening),
            DayTimes.NIGHT: tuple(self.day_times_night),
        }

    def create_speed_intervals(self, speed_intervals):
        for speed_interval in speed_intervals:
            self.speed_intervals.create(**speed_interval)

    def clear_speed_intervals(self):
        return self.speed_intervals.all().delete()

    @property
    def vehicle_groups(self):
        return {
            getattr(MeasuringObjectVehicleClass, f"VEHICLE_GROUP_{i}"): VehicleGroup(
                name=getattr(self, f"vehicle_group{i}_name"),
                classes=[
                    MeasuringObjectVehicleClass(vc)
                    for vc in getattr(self, f"vehicle_group{i}")
                ],
            )
            for i in range(1, 4)
            if getattr(self, f"vehicle_group{i}_name")
        }

    @vehicle_groups.setter
    def vehicle_groups(self, value):
        for vehicle_group_id, vehicle_group in value.items():
            vehicle_group_id_int = int(vehicle_group_id[-1])
            setattr(
                self, f"vehicle_group{vehicle_group_id_int}_name", vehicle_group.name
            )
            setattr(
                self,
                f"vehicle_group{vehicle_group_id_int}",
                list(vehicle_group.classes),
            )


def order_for_speed_intervals():
    return (
        ConfigurationSpeedInterval.objects.aggregate(Max("order"))["order__max"] or 0
    ) + 1


class ConfigurationSpeedInterval(models.Model):
    """
    Speed intervals for Configuration
    """

    name = models.CharField(_("Name"), max_length=30)
    start = models.PositiveSmallIntegerField(_("Interval from"))
    end = models.PositiveSmallIntegerField(_("Interval to"))
    order = models.PositiveSmallIntegerField(default=order_for_speed_intervals)
    configuration = models.ForeignKey(
        "configurations.Configuration",
        verbose_name=_("Configuration"),
        on_delete=models.CASCADE,
        related_name="speed_intervals",
    )

    class Meta:
        verbose_name = _("Speed interval for Configuration")
        verbose_name_plural = _("Speed intervals for Configuration")
        ordering = ("order",)
