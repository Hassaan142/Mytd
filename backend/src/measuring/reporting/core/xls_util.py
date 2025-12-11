# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from enum import Enum, EnumMeta


__all__ = [
    "Turn",
    "CardinalPoint",
    "OrderBy",
    "LabelBy",
    "VehicleClassOTSWorksheetKwargsGenerator",
]

from measuring.reporting.core.types import VehicleClasses


class Turn(int, Enum):
    """Enum for all possible turns (entrance / exit relations)
    on a cardinal point"""

    STRAIGHT_AHEAD = 4
    RIGHT = 2
    LEFT = 6
    SHARP_RIGHT = 1
    HALF_RIGHT = 3
    SHARP_LEFT = 7
    HALF_LEFT = 5
    U_TURN = 0


class CardinalPointEnumMeta(EnumMeta):
    def __new__(mcs, *args, **kwargs):
        enum_class = super().__new__(mcs, *args, **kwargs)
        points = list(enum_class)
        for entrance_point in points:
            entrance_point._turn_for_exit_point = {}
            entrance_point._exit_point_for_turn = {}
            for exit_point in points:
                turn = Turn(
                    (points.index(exit_point) - points.index(entrance_point))
                    % len(points)
                )
                entrance_point._turn_for_exit_point[exit_point] = turn
                entrance_point._exit_point_for_turn[turn] = exit_point
        return enum_class


class CardinalPoint(str, Enum, metaclass=CardinalPointEnumMeta):
    """Enum for all cardinal points"""

    NORTH = "N"
    NORTH_WEST = "NW"
    WEST = "W"
    SOUTH_WEST = "SW"
    SOUTH = "S"
    SOUTH_EAST = "SE"
    EAST = "E"
    NORTH_EAST = "NE"

    def get_turn_for_exit_point(self, point: CardinalPoint) -> Turn:
        return self._turn_for_exit_point[point]

    def get_exit_point_for_turn(self, turn: Turn):
        return self._exit_point_for_turn[turn]


class OrderBy(Enum):
    DIRECTION = "direction"
    NAME = "name"


class LabelBy(Enum):
    DIRECTION = "direction"
    NAME = "name"
    TURN = "turn"


class VehicleClassOTSWorksheetKwargsGenerator:
    def __init__(self, vehicle_class: VehicleClasses):
        self.vehicle_class = vehicle_class
        self.is_pedestrian_class = vehicle_class == VehicleClasses.PEDESTRIAN

    @property
    def _u_turn_allowed(self):
        return not self.is_pedestrian_class

    @property
    def _order_destination_by(self):
        return OrderBy.NAME if self.is_pedestrian_class else OrderBy.DIRECTION

    @property
    def _order_origin_by(self):
        return OrderBy.NAME if self.is_pedestrian_class else OrderBy.DIRECTION

    @property
    def _label_destination_by(self):
        return LabelBy.NAME if self.is_pedestrian_class else LabelBy.TURN

    def get_kwargs(self):
        """Generate kwargs for OdmTimeSeriesWorksheet"""
        return {
            "u_turn_allowed": self._u_turn_allowed,
            "order_destination_by": self._order_destination_by,
            "label_destination_by": self._label_destination_by,
            "order_origin_by": self._order_origin_by,
        }
