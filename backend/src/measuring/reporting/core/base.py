# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import datetime
import typing

from django.utils.formats import time_format
from django.utils.translation import gettext_lazy as _

from measuring.reporting.core.types import VehicleClasses, Weekdays, DayTimes

__all__ = [
    "WEEKDAY_STR_MAP",
    "VEHICLE_CLASS_STR_MAP",
    "ReportMeasuringSite",
    "ReportConfiguration",
    "ReportCreator",
    "DayTimes",
]

from utils.locale import locale_date_format

WEEKDAY_STR_MAP = {
    Weekdays.SUN: _("Sun"),
    Weekdays.MON: _("Mon"),
    Weekdays.TUE: _("Tue"),
    Weekdays.WED: _("Wed"),
    Weekdays.THU: _("Thu"),
    Weekdays.FRI: _("Fri"),
    Weekdays.SAT: _("Sat"),
}

VEHICLE_CLASS_STR_MAP = {
    VehicleClasses.CAR: _("Car"),
    VehicleClasses.BICYCLE: _("Bicycle"),
    VehicleClasses.MOTORBIKE: _("Motorbike"),
    VehicleClasses.CAR_W_TRAILER: _("Car with trailer"),
    VehicleClasses.TRANSPORTER_W_WINDOW: _("Transporter with window"),
    VehicleClasses.TRANSPORTER_WO_WINDOW: _("Transporter without window"),
    VehicleClasses.TRUCK: _("Truck"),
    VehicleClasses.TRUCK_W_TRAILER: _("Truck with trailer"),
    VehicleClasses.SEMI_TRAILER_TRUCK: _("Semi trailer truck"),
    VehicleClasses.BUS: _("Bus"),
    VehicleClasses.PEDESTRIAN: _("Pedestrian"),
    VehicleClasses.PASSENGER_CAR: _("Passenger car"),
    VehicleClasses.LIGHT_TRUCK: _("Light truck"),
    VehicleClasses.SINGLE_UNIT_TRUCK: _("Single unit truck"),
    VehicleClasses.COMBINATION_UNIT_TRUCK: _("Combination unit truck"),
    VehicleClasses.VEHICLE_GROUP_1: _("Vehicle Group 1"),
    VehicleClasses.VEHICLE_GROUP_2: _("Vehicle Group 2"),
    VehicleClasses.VEHICLE_GROUP_3: _("Vehicle Group 3"),
}

DAYTIME_STR_MAP = {
    DayTimes.MORNING: _("Morning"),
    DayTimes.AFTERNOON: _("Afternoon"),
    DayTimes.EVENING: _("Evening"),
}


class ReportMeasuringSite(object):
    """Simple class providing the measuring site information for the report"""

    def __init__(
        self,
        name: str,
        coordinates: typing.Tuple[float, float],
        snapshot_f: typing.Optional[typing.BinaryIO] = None,
        street_map_f: typing.Optional[typing.BinaryIO] = None,
    ):
        self.name = name
        self.coordinates = coordinates
        self.snapshot_f = snapshot_f
        self.street_map_f = street_map_f

    def __repr__(self) -> str:
        return "<{class_name}: {name} ({coordinates})>".format(
            class_name=self.__class__.__name__,
            name=self.name,
            coordinates=self.coordinates,
        )

    def __eq__(self, other: ReportMeasuringSite) -> bool:
        if isinstance(other, self.__class__):
            return self.__dict__ == other.__dict__
        return False

    @property
    def coordinates_str(self) -> str:
        return (
            ""
            if not self.coordinates
            else f"{str(self.coordinates[1])}, {str(self.coordinates[0])}"
        )


class ReportConfiguration(object):
    """Simple class providing the configuration information for the report"""

    DEFAULT_DAY_TIMES = {
        DayTimes.MORNING: (
            datetime.time(5),
            datetime.time(12),
        ),
        DayTimes.AFTERNOON: (
            datetime.time(12),
            datetime.time(17),
        ),
        DayTimes.EVENING: (
            datetime.time(17),
            datetime.time(21),
        ),
    }

    DEFAULT_VEHICLE_CLASSES = tuple(VehicleClasses.all_without_groups)
    DEFAULT_WEEKDAYS = tuple(Weekdays)
    DEFAULT_TIME_INTERVAL = datetime.timedelta(minutes=10)

    def __init__(
        self,
        timezone: str,
        period: typing.Tuple[datetime.datetime, datetime.datetime],
        time_frame: typing.Optional[typing.Tuple[datetime.time, datetime.time]] = None,
        time_interval: typing.Optional[datetime.timedelta] = None,
        weekdays: typing.Optional[typing.FrozenSet[Weekdays]] = None,
        vehicle_classes: typing.Optional[typing.Sequence[VehicleClasses]] = None,
        vehicle_groups: typing.Optional[typing.Dict[VehicleClasses, str]] = None,
        day_times: typing.Dict[
            DayTimes, typing.Tuple[datetime.time, datetime.time]
        ] = None,
    ):
        self.timezone = timezone
        self.period = period
        self.time_frame = (
            time_frame if time_frame else (datetime.datetime.min, datetime.datetime.max)
        )
        self.time_interval = time_interval or self.DEFAULT_TIME_INTERVAL
        self.weekdays = weekdays if weekdays else self.DEFAULT_WEEKDAYS
        self.vehicle_classes = (
            vehicle_classes
            if vehicle_classes is not None
            else self.DEFAULT_VEHICLE_CLASSES
        )
        self.day_times = self.DEFAULT_DAY_TIMES
        self.day_times.update(day_times if day_times is not None else {})
        self.vehicle_groups = vehicle_groups or {}

    @property
    def timezone_str(self) -> str:
        return self.timezone

    @property
    def period_str(self) -> str:
        return "{} - {}".format(
            locale_date_format(self.period[0]),
            locale_date_format(self.period[1]),
        )

    @property
    def time_frame_str(self) -> str:
        return "{} - {}".format(
            time_format(self.time_frame[0]), time_format(self.time_frame[1])
        )

    @property
    def time_interval_str(self) -> str:
        return str(self.time_interval)

    @property
    def weekdays_str(self) -> str:
        return ", ".join(str(WEEKDAY_STR_MAP[weekday]) for weekday in self.weekdays)

    @property
    def vehicle_classes_str(self) -> str:
        return ", ".join(self.vehicle_classes_names.values())

    @property
    def day_times_str(self) -> str:
        return ", ".join(
            "{}-{} ({})".format(
                val[0].strftime("%H:%M"),
                val[1].strftime("%H:%M"),
                str(DAYTIME_STR_MAP[day_time]),
            )
            for day_time, val in self.day_times.items()
        )

    @property
    def vehicle_classes_names(self) -> typing.Dict[VehicleClasses, str]:
        return {
            vehicle_class: self.vehicle_groups[vehicle_class]
            if vehicle_class in self.vehicle_groups
            else str(VEHICLE_CLASS_STR_MAP[vehicle_class])
            for vehicle_class in self.vehicle_classes
        }

    @property
    def vehicle_classes_group_dict(self) -> typing.Dict[VehicleClasses, bool]:
        return {
            vehicle_class: vehicle_class in self.vehicle_groups
            for vehicle_class in self.vehicle_classes
        }

    def __repr__(self) -> str:
        return "\n".join(
            [
                self.__class__.__name__,
                self.timezone_str,
                self.period_str,
                self.time_frame_str,
                self.time_frame_str,
                self.weekdays_str,
                self.vehicle_classes_str,
                self.day_times_str,
            ]
        )

    def __eq__(self, other: ReportConfiguration) -> bool:
        if isinstance(other, self.__class__):
            return self.__dict__ == other.__dict__
        return False


class ReportCreator(object):
    """Simple class providing the creator information for the report"""

    def __init__(
        self,
        name: str,
        email: str,
        country_code: typing.Optional[str] = None,
        city: typing.Optional[str] = None,
        postal_code: typing.Optional[str] = None,
        street: typing.Optional[str] = None,
        phone: typing.Optional[str] = None,
        logo_f: typing.Optional[typing.BinaryIO] = None,
    ):
        self.name = name
        self.email = email
        self.country_code = country_code
        self.city = city
        self.postal_code = postal_code
        self.street = street
        self.phone = phone
        self.logo_f = logo_f

    def __repr__(self) -> str:
        info_data = [self.name, self.email]
        address_str = self.address_str
        if address_str:
            info_data.insert(1, address_str)
        info = "\n".join(info_data)
        if self.phone:
            info = "{}\n{}".format(info, self.phone)
        return "<{class_name}:\n{info}>".format(
            class_name=self.__class__.__name__, info=info
        )

    def __eq__(self, other: ReportCreator) -> bool:
        if isinstance(other, self.__class__):
            return self.__dict__ == other.__dict__
        return False

    @property
    def address_str(self) -> str:
        """address string (w/o street)"""
        address_tuple = [self.city, self.postal_code, self.country_code]
        address_str = ", ".join(address_tuple) if all(address_tuple) else ""
        if self.street and address_str:
            address_str = "{}\n{}".format(self.street, address_str)
        return address_str
