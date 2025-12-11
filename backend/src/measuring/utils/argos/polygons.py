# -*- coding: utf-8 -*-
import math
import typing
from shapely.geometry import Polygon

from measuring.utils.argos.directions import resolve_direction_conflicts
from measuring.utils.datastructures import MeasuringObjectMultiDirection
from measuring.importing.argos import ArgosPortLine, ArgosPolygon


class ArgosPolygons:
    center_point_x = 0.5
    center_point_y = 0.5

    clockwise_sorted_directions = {
        MeasuringObjectMultiDirection.N.value: {
            "start_angle": 337.6,
            "end_angle": 22.6,
        },
        MeasuringObjectMultiDirection.NE.value: {
            "start_angle": 22.6,
            "end_angle": 67.6,
        },
        MeasuringObjectMultiDirection.E.value: {
            "start_angle": 67.6,
            "end_angle": 112.5,
        },
        MeasuringObjectMultiDirection.SE.value: {
            "start_angle": 112.6,
            "end_angle": 157.6,
        },
        MeasuringObjectMultiDirection.S.value: {
            "start_angle": 157.6,
            "end_angle": 202.6,
        },
        MeasuringObjectMultiDirection.SW.value: {
            "start_angle": 202.6,
            "end_angle": 247.6,
        },
        MeasuringObjectMultiDirection.W.value: {
            "start_angle": 247.6,
            "end_angle": 292.6,
        },
        MeasuringObjectMultiDirection.NW.value: {
            "start_angle": 292.6,
            "end_angle": 337.6,
        },
    }

    @classmethod
    def calculate_directions(
        cls, polygons: typing.Sequence[ArgosPolygon]
    ) -> typing.List[MeasuringObjectMultiDirection]:
        """
        Calculate directions of given polygons relative to a center point with north facing up.
        """
        directions = []
        for polygon in polygons:
            shapely_polygon_points = cls._get_shapely_points_from_port_lines(
                polygon.port_lines
            )

            try:
                shapely_polygon = Polygon(shapely_polygon_points)
            except ValueError:
                continue

            angle = cls._get_angle(
                shapely_polygon.centroid.x, shapely_polygon.centroid.y
            )

            directions.append(cls.get_direction_from_angle(angle))

        return resolve_direction_conflicts(directions)

    @classmethod
    def get_direction_from_angle(cls, angle: float) -> MeasuringObjectMultiDirection:
        """
        Determine direction using angle
        """
        for direction_name, configuration in cls.clockwise_sorted_directions.items():
            # Radian wraps around after 360 when direction is north
            if direction_name == MeasuringObjectMultiDirection.N.name and (
                angle > configuration["start_angle"]
                or angle < configuration["end_angle"]
            ):
                return MeasuringObjectMultiDirection.N
            if configuration["start_angle"] <= angle < configuration["end_angle"]:
                return MeasuringObjectMultiDirection(direction_name)

    @classmethod
    def _get_angle(cls, x: float, y: float, make_positive=True) -> float:
        (dx, dy) = (
            cls.center_point_x - x,
            cls.center_point_y - y,
        )
        angle = math.degrees(math.atan2(float(dx), float(dy)))
        if make_positive and angle < 0:
            angle += 360
        return angle

    @staticmethod
    def _get_shapely_points_from_port_lines(
        port_lines: typing.List[ArgosPortLine],
    ) -> typing.List[typing.Tuple[float, float]]:
        """Get points to generate a shapely polygon (Convert PortLines into points)"""
        # Assuming the portlines actually form a polygon...
        shapely_polygon_points = []
        for line in port_lines:
            shapely_polygon_points.append((line.x1, line.y1))

        return shapely_polygon_points
