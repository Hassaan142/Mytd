# -*- coding: utf-8 -*-
import itertools
import math
import typing

from measuring.utils.argos.directions import resolve_direction_conflicts
from measuring.utils.argos.geometry import calculate_orthogonal_lines
from measuring.utils.datastructures import MeasuringObjectMultiDirection
from measuring.importing.argos import ArgosPortLine, ArgosDistanceLine


class ArgosPortLines:
    @staticmethod
    def parse(*port_lines: typing.Mapping[str, typing.Any]):
        return [ArgosPortLine(**pl) for pl in port_lines]

    @staticmethod
    def calculate_directions(
        port_lines: typing.List[ArgosPortLine], resolve_direction_conflicts: bool = True
    ) -> typing.List[MeasuringObjectMultiDirection]:

        if not port_lines:
            return []

        cropped_port_lines = ArgosPortLines._autocrop(port_lines)
        directions = [
            ArgosPortLines._calculate_direction(port_line)
            for port_line in cropped_port_lines
        ]

        if not resolve_direction_conflicts:
            return directions

        return ArgosPortLines.resolve_direction_conflicts(directions, port_lines)

    @staticmethod
    def resolve_direction_conflicts(
        directions: typing.List[MeasuringObjectMultiDirection],
        port_lines: typing.List[ArgosPortLine],
    ) -> typing.List[MeasuringObjectMultiDirection]:
        return resolve_direction_conflicts(directions)

    @staticmethod
    def _get_angle(x1: float, y1: float, x2: float, y2: float) -> float:
        return math.degrees(math.atan2(y2 - y1, x2 - x1)) % 180

    @staticmethod
    def _calculate_direction(port_line: ArgosPortLine) -> MeasuringObjectMultiDirection:
        p_center = (
            (port_line.x2 - port_line.x1) / 2 + port_line.x1,
            (port_line.y2 - port_line.y1) / 2 + port_line.y1,
        )

        direction_str = "{}{}".format(
            "S" if p_center[1] >= 0.666 else "N" if p_center[1] < 0.333 else "",
            "E" if p_center[0] >= 0.666 else "W" if p_center[0] < 0.333 else "",
        )

        if not direction_str:
            direction_str = "{}{}".format(
                "S" if p_center[1] >= 0.5 else "N",
                "E" if p_center[0] >= 0.5 else "W",
            )

        direction = MeasuringObjectMultiDirection(direction_str)
        angle = ArgosPortLines._get_angle(
            port_line.x1, port_line.y1, port_line.x2, port_line.y2
        )
        if direction == MeasuringObjectMultiDirection.SW:
            direction = (
                MeasuringObjectMultiDirection.S
                if angle < 15 or angle > 165
                else MeasuringObjectMultiDirection.SW
                if angle < 75
                else MeasuringObjectMultiDirection.W
            )
        elif direction == MeasuringObjectMultiDirection.SE:
            direction = (
                MeasuringObjectMultiDirection.S
                if angle < 15 or angle > 165
                else MeasuringObjectMultiDirection.SE
                if angle > 105
                else MeasuringObjectMultiDirection.E
            )
        elif direction == MeasuringObjectMultiDirection.NW:
            direction = (
                MeasuringObjectMultiDirection.N
                if angle < 15 or angle > 165
                else MeasuringObjectMultiDirection.NW
                if angle > 105
                else MeasuringObjectMultiDirection.W
            )
        elif direction == MeasuringObjectMultiDirection.NE:
            direction = (
                MeasuringObjectMultiDirection.N
                if angle < 15 or angle > 165
                else MeasuringObjectMultiDirection.NE
                if angle < 75
                else MeasuringObjectMultiDirection.E
            )
        elif direction == MeasuringObjectMultiDirection.S:
            direction = (
                MeasuringObjectMultiDirection.S
                if angle < 25 or angle > 155
                else MeasuringObjectMultiDirection.SW
                if angle < 90
                else MeasuringObjectMultiDirection.SE
            )
        elif direction == MeasuringObjectMultiDirection.N:
            direction = (
                MeasuringObjectMultiDirection.N
                if angle < 25 or angle > 145
                else MeasuringObjectMultiDirection.NE
                if angle < 90
                else MeasuringObjectMultiDirection.NW
            )
        elif direction == MeasuringObjectMultiDirection.E:
            direction = (
                MeasuringObjectMultiDirection.E
                if 75 < angle < 105
                else MeasuringObjectMultiDirection.NE
                if angle < 90
                else MeasuringObjectMultiDirection.SE
            )
        elif direction == MeasuringObjectMultiDirection.W:
            direction = (
                MeasuringObjectMultiDirection.W
                if 75 < angle < 105
                else MeasuringObjectMultiDirection.SW
                if angle < 90
                else MeasuringObjectMultiDirection.NW
            )

        return direction

    @staticmethod
    def _crop_points(points: typing.Sequence[float]) -> typing.Sequence[float]:
        shift = min(points)
        shifted_points = [p - shift for p in points]
        stretch = 1.0 / max(shifted_points)
        return [p * stretch for p in shifted_points]

    @staticmethod
    def _autocrop(
        port_lines: typing.Sequence[ArgosPortLine],
    ) -> typing.Sequence[ArgosPortLine]:
        x_points = []
        y_points = []
        for line in port_lines:
            x_points.append(line.x1)
            x_points.append(line.x2)
            y_points.append(line.y1)
            y_points.append(line.y2)

        cropped_x_points = ArgosPortLines._crop_points(x_points)
        cropped_y_points = ArgosPortLines._crop_points(y_points)

        cropped_lines = []
        for i in range(0, len(port_lines)):
            cropped_points_idx = i * 2
            cropped_lines.append(
                ArgosPortLine(
                    **{
                        "name": port_lines[i].name,
                        "x1": cropped_x_points[cropped_points_idx],
                        "y1": cropped_y_points[cropped_points_idx],
                        "x2": cropped_x_points[cropped_points_idx + 1],
                        "y2": cropped_y_points[cropped_points_idx + 1],
                    }
                )
            )

        return cropped_lines

    @staticmethod
    def create_from_distance_lines(
        distance_lines: typing.Sequence[ArgosDistanceLine],
        image_shape: typing.Tuple[int, int],
        pitch_angle: float = None,
    ) -> typing.Tuple[ArgosPortLine, ...]:
        return tuple(
            itertools.chain(
                *[
                    ArgosPortLines.create_from_distance_line(
                        distance_line=distance_line,
                        image_shape=image_shape,
                        names=(chr(65 + i), chr(66 + i)),
                        pitch_angle=pitch_angle,
                    )
                    for i, distance_line in enumerate(distance_lines)
                ]
            )
        )

    @staticmethod
    def create_from_distance_line(
        distance_line: ArgosDistanceLine,
        image_shape: typing.Tuple[int, int],
        names: typing.Optional[typing.Tuple[str, str]] = ("A", "B"),
        pitch_angle: float = None,
    ) -> typing.Tuple[ArgosPortLine, ArgosPortLine]:
        return calculate_orthogonal_lines(
            distance_line, image_shape, names, pitch_angle=pitch_angle
        )
