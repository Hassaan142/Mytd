from __future__ import annotations

import enum

from django.utils.functional import classproperty


VEHICLE_GROUP_PREFIX = "VEHICLE_GROUP_"


@enum.unique
class VehicleClasses(str, enum.Enum):
    """Enum representing vehicle classes"""

    CAR = "CAR"
    BICYCLE = "BICYCLE"
    MOTORBIKE = "MOTORBIKE"
    CAR_W_TRAILER = "CAR_W_TRAILER"
    TRANSPORTER_W_WINDOW = "TRANSPORTER_W_WINDOW"
    TRANSPORTER_WO_WINDOW = "TRANSPORTER_WO_WINDOW"
    TRUCK = "TRUCK"
    TRUCK_W_TRAILER = "TRUCK_W_TRAILER"
    SEMI_TRAILER_TRUCK = "SEMI_TRAILER_TRUCK"
    BUS = "BUS"
    PEDESTRIAN = "PEDESTRIAN"
    # US classes
    PASSENGER_CAR = "PASSENGER_CAR"
    LIGHT_TRUCK = "LIGHT_TRUCK"
    SINGLE_UNIT_TRUCK = "SINGLE_UNIT_TRUCK"
    COMBINATION_UNIT_TRUCK = "COMBINATION_UNIT_TRUCK"
    # Vehicle groups
    VEHICLE_GROUP_1 = "VEHICLE_GROUP_1"
    VEHICLE_GROUP_2 = "VEHICLE_GROUP_2"
    VEHICLE_GROUP_3 = "VEHICLE_GROUP_3"

    @classproperty
    def all_without_groups(cls):
        return [vc for vc in cls if not str(vc.value).startswith(VEHICLE_GROUP_PREFIX)]

    @classproperty
    def europe(cls):
        return [
            vc
            for vc in cls
            # Filter out US classes
            if vc
            not in (
                cls.PASSENGER_CAR,
                cls.LIGHT_TRUCK,
                cls.SINGLE_UNIT_TRUCK,
                cls.COMBINATION_UNIT_TRUCK,
            )
        ]

    @classproperty
    def europe_without_groups(cls):
        return [
            vc
            for vc in cls.europe
            if not str(vc.value).startswith(VEHICLE_GROUP_PREFIX)
        ]


@enum.unique
class Weekdays(enum.IntEnum):
    """Enum representing weekdays"""

    SUN = 1
    MON = 2
    TUE = 3
    WED = 4
    THU = 5
    FRI = 6
    SAT = 7

    @property
    def iso_weekday(self):
        return ((self.value - 2) % 7) + 1

    @property
    def py_weekday(self):
        return (self.value - 2) % 7

    @classmethod
    def from_iso_weekday(cls, iso_weekday: int):
        return cls((iso_weekday % 7) + 1)

    @classmethod
    def from_py_weekday(cls, py_weekday: int):
        return cls(((py_weekday + 1) % 7) + 1)


@enum.unique
class DayTimes(str, enum.Enum):
    MORNING = "morning"
    AFTERNOON = "afternoon"
    EVENING = "evening"
