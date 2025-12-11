# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import collections
import datetime
import math
import operator
import typing
from abc import ABCMeta, abstractmethod
from dataclasses import dataclass
from enum import Enum

import pandas as pd
from django.utils.translation import gettext_lazy as _
from reportlab.graphics import shapes
from reportlab.graphics.charts.axes import XCategoryAxis, YValueAxis
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.legends import Legend
from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.charts.piecharts import Pie
from reportlab.graphics.charts.textlabels import Label
from reportlab.graphics.widgetbase import Widget
from reportlab.graphics.widgets.markers import makeMarker
from reportlab.graphics.widgets.table import TableWidget
from reportlab.lib import colors
from reportlab.lib.colors import Color, HexColor
from reportlab.pdfbase.pdfmetrics import stringWidth

from measuring.reporting.core.types import VehicleClasses

__all__ = [
    "CardinalPoint",
    "IntersectionDiagramText",
    "OriginDestinationDiagramOptions",
    "IntersectionDiagram",
    "SingleOriginIntersectionVehicleClassesDiagram",
    "SpeedFigureTable",
    "TimeStackedBarDiagram",
    "TimeLineChartDiagram",
    "SpeedBinStackedBarDiagram",
    "VehicleClassPieDiagram",
    "ExtendedVehicleClassTable",
    "VehicleClassTable",
    "MAIN_COLOR_SCHEME",
]

MAIN_COLOR_SCHEME = [
    HexColor("#3F51B5"),
    HexColor("#009688"),
    HexColor("#FFC107"),
    HexColor("#FF5722"),
    HexColor("#9C27B0"),
    HexColor("#03A9F4"),
    HexColor("#8BC34A"),
    HexColor("#FF9800"),
    HexColor("#E91E63"),
    HexColor("#2196F3"),
    HexColor("#4CAF50"),
    HexColor("#FFEB3B"),
    HexColor("#673AB7"),
    HexColor("#00BCD4"),
    HexColor("#CDDC39"),
    HexColor("#9E9E9E"),
    HexColor("#607D8B"),
]
_MAIN_FONT = "DejaVuSans"


class CardinalPoint(str, Enum):
    """Enum for all cardinal points"""

    NORTH = "N"
    WEST = "W"
    SOUTH = "S"
    EAST = "E"
    NORTH_WEST = "NW"
    NORTH_EAST = "NE"
    SOUTH_WEST = "SW"
    SOUTH_EAST = "SE"

    @property
    def opposite(self) -> "CardinalPoint":
        if self == self.NORTH:
            return self.SOUTH
        elif self == self.SOUTH:
            return self.NORTH
        elif self == self.EAST:
            return self.WEST
        elif self == self.WEST:
            return self.EAST
        elif self == self.NORTH_EAST:
            return self.SOUTH_WEST
        elif self == self.SOUTH_WEST:
            return self.NORTH_EAST
        elif self == self.SOUTH_EAST:
            return self.NORTH_WEST
        elif self == self.NORTH_WEST:
            return self.SOUTH_EAST

    @property
    def angle(self):
        """angle to the x-axis in degrees"""
        if self == self.EAST:
            return 0
        elif self == self.NORTH_EAST:
            return 45
        elif self == self.NORTH:
            return 90
        elif self == self.NORTH_WEST:
            return 135
        elif self == self.WEST:
            return 180
        elif self == self.SOUTH_WEST:
            return 225
        elif self == self.SOUTH:
            return 270
        elif self == self.SOUTH_EAST:
            return 315


class IntersectionDiagramText(Enum):
    SUMMARY_LABEL_IN = 0
    SUMMARY_LABEL_OUT = 1
    SUMMARY_LABEL_TOTAL = 2


def _rotate(
    origin: typing.Tuple[float, float], point: typing.Tuple[float, float], angle: float
) -> typing.Tuple[float, float]:
    """
    Rotate a point counterclockwise by a given angle around a given origin.
    The angle should be given in radians.
    see: https://stackoverflow.com/questions/34372480/rotate-point-about-another-point-in-degrees-python  # noqa
    """
    ox, oy = origin
    px, py = point

    qx = ox + math.cos(angle) * (px - ox) - math.sin(angle) * (py - oy)
    qy = oy + math.sin(angle) * (px - ox) + math.cos(angle) * (py - oy)
    return qx, qy


class CardinalPointCoordinate(object):
    """Class for handling coordinates relative to a cardinal point"""

    def __init__(
        self,
        cardinal_point: CardinalPoint,
        point: typing.Optional[typing.Tuple[float, float]] = None,
    ):
        self._cardinal_point = cardinal_point
        self._point = (
            point
            if point
            else (
                0.0,
                0.0,
            )
        )

    @property
    def point(self):
        return self._point

    def __add__(self, other: "CardinalPointCoordinate") -> "CardinalPointCoordinate":
        return CardinalPointCoordinate(
            self._cardinal_point,
            (self.point[0] + other.point[0], self.point[1] + other.point[1]),
        )

    @property
    def translated_point(self) -> typing.Optional[typing.Tuple[float, float]]:
        return _rotate(
            (
                0.5,
                0.5,
            ),
            (
                1.0 - self.point[1],
                0.5 + self.point[0],
            ),
            math.radians(self._cardinal_point.angle),
        )


class PanelType(Enum):
    ON = -1
    OUT = 1


class OriginDestinationDiagramOptions(object):
    """Class for optional arguments to OriginDestinationDiagram"""

    _DEFAULT_SEPARATOR_HEIGHT = 0.05
    _DEFAULT_SEPARATOR_WIDTH = 0.00025
    _DEFAULT_SEPARATOR_COLOR = colors.black
    _DEFAULT_RIBBON_COLORS = {
        CardinalPoint.NORTH: Color(148 / 255, 103 / 255, 189 / 255),
        CardinalPoint.WEST: Color(127 / 255, 127 / 255, 127 / 255),
        CardinalPoint.SOUTH: Color(227 / 255, 119 / 255, 194 / 255),
        CardinalPoint.EAST: Color(140 / 255, 86 / 255, 75 / 255),
        CardinalPoint.NORTH_WEST: Color(255 / 255, 127 / 255, 14 / 255),
        CardinalPoint.SOUTH_WEST: Color(31 / 255, 119 / 255, 180 / 255),
        CardinalPoint.NORTH_EAST: Color(44 / 255, 160 / 255, 44 / 255),
        CardinalPoint.SOUTH_EAST: Color(214 / 255, 39 / 255, 40 / 255),
    }
    _DEFAULT_RIBBON_OPACITY = 0.6
    _DEFAULT_RIBBON_OPACITIES = {
        CardinalPoint.NORTH: _DEFAULT_RIBBON_OPACITY,
        CardinalPoint.SOUTH: _DEFAULT_RIBBON_OPACITY,
        CardinalPoint.WEST: _DEFAULT_RIBBON_OPACITY,
        CardinalPoint.EAST: _DEFAULT_RIBBON_OPACITY,
        CardinalPoint.NORTH_WEST: _DEFAULT_RIBBON_OPACITY,
        CardinalPoint.SOUTH_WEST: _DEFAULT_RIBBON_OPACITY,
        CardinalPoint.NORTH_EAST: _DEFAULT_RIBBON_OPACITY,
        CardinalPoint.SOUTH_EAST: _DEFAULT_RIBBON_OPACITY,
    }

    def __init__(
        self,
        separator_height: typing.Optional[int] = None,
        separator_width: typing.Optional[float] = None,
        separator_color: typing.Optional[Color] = None,
        ribbon_opacities: typing.Optional[typing.Dict[str, float]] = None,
        ribbon_colors: typing.Optional[typing.Dict[str, Color]] = None,
    ):
        self._separator_height = (
            separator_height
            if separator_height is not None
            else self._DEFAULT_SEPARATOR_HEIGHT
        )
        self._separator_width = (
            separator_width
            if separator_width is not None
            else self._DEFAULT_SEPARATOR_WIDTH
        )
        self._separator_color = (
            separator_color
            if separator_color is not None
            else self._DEFAULT_SEPARATOR_COLOR
        )
        self._ribbon_opacities = (
            ribbon_opacities
            if ribbon_opacities is not None
            else self._DEFAULT_RIBBON_OPACITIES
        )
        self._ribbon_colors = (
            ribbon_colors if ribbon_colors is not None else self._DEFAULT_RIBBON_COLORS
        )

    @property
    def separator_height(self) -> int:
        return self._separator_height

    @property
    def separator_width(self) -> float:
        return self._separator_width

    @property
    def separator_color(self) -> Color:
        return self._separator_color

    @property
    def ribbon_opacities(self) -> typing.Dict[str, float]:
        return self._ribbon_opacities

    @property
    def ribbon_colors(self) -> typing.Dict[str, Color]:
        return self._ribbon_colors


class IntersectionDiagram(Widget):
    """Intersection diagram that draws origin destination ribbons"""

    # TODO: define ribbon colors for SW, NW, SE, NE other than black

    _RIBBON_PADDING = 0.005
    _RIBBON_MIN_WIDTH = 0.005
    _RIBBON_PANEL_MAX_WIDTH = 0.125

    _CARDINAL_POINTS_DRAWING_ORDER = [
        CardinalPoint.SOUTH,
        CardinalPoint.SOUTH_EAST,
        CardinalPoint.EAST,
        CardinalPoint.NORTH_EAST,
        CardinalPoint.NORTH,
        CardinalPoint.NORTH_WEST,
        CardinalPoint.WEST,
        CardinalPoint.SOUTH_WEST,
    ]

    _DIRECTIONAL_ARROW_HEIGHT = 0.02
    _DIRECTIONAL_ARROW_MARGIN = 0.01
    _DIRECTIONAL_LABEL_MARGIN = _DIRECTIONAL_ARROW_MARGIN
    _SUMMARY_LABEL_MARGIN = _DIRECTIONAL_LABEL_MARGIN + 0.08

    _LABELS_FONT_SIZE = 0.0155
    _LABELS_FONT_NAME = "DejaVuSans"
    _LABELS_HEADING_FONT_NAME = "Courier-BoldOblique"

    _SUMMARY_LABEL_IN_DEFAULT_TEXT = _("In")
    _SUMMARY_LABEL_OUT_DEFAULT_TEXT = _("Out")
    _SUMMARY_LABEL_TOTAL_DEFAULT_TEXT = _("Total")

    def __init__(
        self,
        data: typing.Dict[CardinalPoint, typing.Dict[CardinalPoint, int]],
        dimension: float,
        names: typing.Optional[typing.Dict[CardinalPoint, str]] = None,
        texts: typing.Optional[typing.Dict[IntersectionDiagramText, str]] = None,
        options: typing.Optional[OriginDestinationDiagramOptions] = None,
    ):

        self._data = data
        self._dimension = dimension
        self._names = names or {}
        self._texts = texts or {}
        self._options = options or OriginDestinationDiagramOptions()

        self._data_max = 0
        self._orig_panel_sums = collections.defaultdict(int)
        self._dest_panel_sums = collections.defaultdict(int)
        cardinal_points = []
        reversed_data = collections.defaultdict(dict)
        for orig in self._data:
            for dest in self._data[orig]:
                if self._data[orig][dest] > 0:
                    cardinal_points.append(orig)
                    cardinal_points.append(dest)
                    reversed_data[dest][orig] = self._data[orig][dest]
                    self._orig_panel_sums[orig] += self._data[orig][dest]
                    self._dest_panel_sums[dest] += self._data[orig][dest]
                    self._data_max = max(self._data_max, self._data[orig][dest])

        self._cardinal_points = set(cardinal_points)
        self._panel_pos = {
            pt: {
                cp: [
                    0.0,
                    0.0,
                ]
                for cp in self._cardinal_points
            }
            for pt in list(PanelType)
        }

        # calculate the ribbon width reverence value and width
        self._ribbon_ref_width = self._ribbon_ref_value = 0
        if self._data:
            panel_max_orig = max(self._orig_panel_sums, key=self._orig_panel_sums.get)
            panel_max_dest = max(self._dest_panel_sums, key=self._dest_panel_sums.get)
            biggest_panel_values = list(
                (
                    self._data[panel_max_orig]
                    if self._orig_panel_sums[panel_max_orig]
                    > self._dest_panel_sums[panel_max_dest]
                    else reversed_data[panel_max_dest]
                ).values()
            )
            biggest_panel_values_sum = float(sum(biggest_panel_values))
            biggest_panel_values_ribbon_widths = [
                max(
                    v / biggest_panel_values_sum * self._RIBBON_PANEL_MAX_WIDTH,
                    self._RIBBON_MIN_WIDTH,
                )
                for v in biggest_panel_values
            ]
            max_panel_width = float(sum(biggest_panel_values_ribbon_widths))
            # We might need to recalculate the width
            # because some ribbons were smaller than the minimal
            # allowed ribbon width
            if max_panel_width > self._RIBBON_PANEL_MAX_WIDTH:
                biggest_panel_values_ribbon_widths = [
                    w / max_panel_width * self._RIBBON_PANEL_MAX_WIDTH
                    for w in biggest_panel_values_ribbon_widths
                ]
            self._ribbon_ref_width = max(biggest_panel_values_ribbon_widths)
            self._ribbon_ref_value = biggest_panel_values[
                biggest_panel_values_ribbon_widths.index(self._ribbon_ref_width)
            ]

    @property
    def dimension(self):
        return self._dimension

    def _draw_directional_names_and_summaries(self, g: shapes.Group) -> None:
        for cardinal_point in self._cardinal_points:
            p = (
                0.0,
                -self._SUMMARY_LABEL_MARGIN,
            )
            x, y = CardinalPointCoordinate(cardinal_point, p).translated_point
            total_in = self._orig_panel_sums.get(cardinal_point, 0)
            total_out = self._dest_panel_sums.get(cardinal_point, 0)
            lbl = Label(
                x=x,
                y=y,
                angle=((cardinal_point.angle + 135) % 180 - 45) % 360,
                fontSize=self._LABELS_FONT_SIZE,
                fontName=self._LABELS_FONT_NAME,
                textAnchor="middle",
            )
            lbl.setText(
                "{}: {}  {}: {}\n{}: {}\n{}".format(
                    self._texts.get(
                        IntersectionDiagramText.SUMMARY_LABEL_IN,
                        self._SUMMARY_LABEL_IN_DEFAULT_TEXT,
                    ),
                    str(total_in),
                    self._texts.get(
                        IntersectionDiagramText.SUMMARY_LABEL_OUT,
                        self._SUMMARY_LABEL_OUT_DEFAULT_TEXT,
                    ),
                    str(total_out),
                    self._texts.get(
                        IntersectionDiagramText.SUMMARY_LABEL_TOTAL,
                        self._SUMMARY_LABEL_TOTAL_DEFAULT_TEXT,
                    ),
                    str(total_out + total_in),
                    self._names.get(cardinal_point, cardinal_point.name),
                )
            )
            g.add(lbl)

    def _draw_directional_arrows(self, g: shapes.Group) -> None:
        for cardinal_point in self._cardinal_points:
            panel_pos_start, panel_pos_end = self._panel_pos[PanelType.ON][
                cardinal_point
            ]
            p1 = CardinalPointCoordinate(
                cardinal_point,
                (
                    -panel_pos_start,
                    -self._DIRECTIONAL_ARROW_MARGIN,
                ),
            ).translated_point
            p2 = CardinalPointCoordinate(
                cardinal_point,
                (
                    -panel_pos_end,
                    -self._DIRECTIONAL_ARROW_MARGIN,
                ),
            ).translated_point
            p3 = CardinalPointCoordinate(
                cardinal_point,
                (
                    -((panel_pos_end - panel_pos_start) / 2.0 + panel_pos_start),
                    -self._DIRECTIONAL_ARROW_MARGIN - self._DIRECTIONAL_ARROW_HEIGHT,
                ),
            ).translated_point

            g.add(
                shapes.Polygon(
                    points=(
                        p1[0],
                        p1[1],
                        p2[0],
                        p2[1],
                        p3[0],
                        p3[1],
                    ),
                    fillColor=self._options.ribbon_colors[cardinal_point],
                    strokeColor=self._options.ribbon_colors[cardinal_point],
                    fillOpacity=self._options.ribbon_opacities[cardinal_point],
                    # Setting strokeOpacity sometimes "cuts off" the polygon.
                    # Looks like a reportlab bug.
                    # strokeOpacity=self._options.ribbon_opacities[cardinal_point],
                    strokeWidth=0,
                )
            )

    def _draw_cardinal_point_ribbon(
        self,
        g: shapes.Group,
        orig: CardinalPoint,
        dest: CardinalPoint,
        from_point: typing.Tuple[float, float],
        to_point: typing.Tuple[float, float],
        **kwargs,
    ) -> None:

        p_from = CardinalPointCoordinate(orig, from_point).translated_point
        p_to = CardinalPointCoordinate(dest, to_point).translated_point
        p = shapes.Path(**kwargs)
        p.moveTo(p_from[0], p_from[1])

        if orig.opposite == dest:
            p.lineTo(p_to[0], p_to[1])
        else:
            # find intersection point
            if orig == dest:
                p_intersect = CardinalPointCoordinate(
                    orig,
                    (
                        0,
                        self._DIRECTIONAL_ARROW_HEIGHT * 10,
                    ),
                ).translated_point
            else:
                angle_from, angle_to = orig.angle, dest.angle
                slope_from = math.tan(math.radians(angle_from))
                intercept_from = p_from[1] - slope_from * p_from[0]
                slope_to = math.tan(math.radians(angle_to))
                intercept_to = p_to[1] - slope_to * p_to[0]
                p_intersect = (
                    (intercept_to - intercept_from) / (slope_from - slope_to),
                    (slope_from * intercept_to - slope_to * intercept_from)
                    / (slope_from - slope_to),
                )
            p.curveTo(
                p_from[0], p_from[1], p_intersect[0], p_intersect[1], p_to[0], p_to[1]
            )

        g.add(p)

    def _draw_cardinal_point_ribbon_label(
        self,
        g: shapes.Group,
        cardinal_point: CardinalPoint,
        point: typing.Tuple[float, float],
        text: str,
    ) -> None:

        x, y = CardinalPointCoordinate(cardinal_point, point).translated_point
        angle = ((cardinal_point.angle + 45) % 180 - 45) % 360
        anchor = "w" if angle == cardinal_point.angle else "e"

        lbl = Label(
            x=x,
            y=y,
            angle=angle,
            fontSize=self._LABELS_FONT_SIZE,
            fontName=self._LABELS_FONT_NAME,
            boxAnchor=anchor,
        )
        lbl.setText(text)
        g.add(lbl)

    def _draw_cardinal_point_ribbon_and_label(
        self, g: shapes.Group, orig: CardinalPoint, dest: CardinalPoint
    ) -> None:

        c = self._data.get(orig, {}).get(dest, None)
        if not c:
            return

        w = max(
            (c / self._ribbon_ref_value) * self._ribbon_ref_width,
            self._RIBBON_MIN_WIDTH,
        )
        stroke_kwargs = {
            "strokeWidth": w,
            "strokeOpacity": self._options.ribbon_opacities[orig],
            "strokeColor": self._options.ribbon_colors[orig],
        }

        self._panel_pos[PanelType.OUT][orig][1] += self._RIBBON_PADDING
        self._panel_pos[PanelType.ON][dest][1] += self._RIBBON_PADDING

        if orig.opposite == dest:
            new_pos = max(
                self._panel_pos[PanelType.OUT][orig][1],
                self._panel_pos[PanelType.ON][dest][1],
            )
            self._panel_pos[PanelType.OUT][orig][1] = self._panel_pos[PanelType.ON][
                dest
            ][1] = new_pos

        if self._panel_pos[PanelType.OUT][orig][0] == 0.0:
            self._panel_pos[PanelType.OUT][orig][0] = self._panel_pos[PanelType.OUT][
                orig
            ][1]
        if self._panel_pos[PanelType.ON][dest][0] == 0.0:
            self._panel_pos[PanelType.ON][dest][0] = self._panel_pos[PanelType.ON][
                dest
            ][1]

        ribbon_stroke_half_width = w / 2.0
        self._panel_pos[PanelType.OUT][orig][1] += ribbon_stroke_half_width
        self._panel_pos[PanelType.ON][dest][1] += ribbon_stroke_half_width

        new_point_orig = (
            self._panel_pos[PanelType.OUT][orig][1],
            0.0,
        )
        new_point_dest = (
            -self._panel_pos[PanelType.ON][dest][1],
            0.0,
        )
        label_p = (
            new_point_orig[0],
            new_point_orig[1] - self._DIRECTIONAL_LABEL_MARGIN,
        )

        self._draw_cardinal_point_ribbon(
            g, orig, dest, new_point_orig, new_point_dest, **stroke_kwargs
        )
        self._draw_cardinal_point_ribbon_label(
            g, orig, label_p, str(self._data[orig][dest])
        )

        self._panel_pos[PanelType.OUT][orig][1] += ribbon_stroke_half_width
        self._panel_pos[PanelType.ON][dest][1] += ribbon_stroke_half_width

    def _draw_cardinal_point_on_out_separators(self, g: shapes.Group) -> None:
        for cp in self._cardinal_points:
            line_from = CardinalPointCoordinate(cp).translated_point
            line_to = CardinalPointCoordinate(
                cp,
                (
                    0.0,
                    self._options.separator_height,
                ),
            ).translated_point
            g.add(
                shapes.Line(
                    line_from[0],
                    line_from[1],
                    line_to[0],
                    line_to[1],
                    strokeWidth=self._options.separator_width,
                    strokeColor=self._options.separator_color,
                )
            )

    def draw(self) -> shapes.Group:
        g = self._draw()
        bounds = g.getBounds()
        if bounds:
            w, h = bounds[2] - bounds[0], bounds[3] - bounds[1]
            h_scale_factor = self._dimension / h
            w_scale_factor = self._dimension / w
            scale_factor = min(h_scale_factor, w_scale_factor)
            g.scale(scale_factor, scale_factor)
            g.translate(-bounds[0], -bounds[1])
        return g

    def _draw(self) -> shapes.Group:
        g = shapes.Group()

        cardinal_points = [
            cp
            for cp in self._CARDINAL_POINTS_DRAWING_ORDER
            if cp in self._cardinal_points
        ]
        cardinal_points_len = len(cardinal_points)
        cardinal_points_range = range(cardinal_points_len)
        for i in cardinal_points_range:
            for j in cardinal_points_range:
                self._draw_cardinal_point_ribbon_and_label(
                    g,
                    cardinal_points[(i + j) % cardinal_points_len],
                    cardinal_points[j],
                )

        self._draw_cardinal_point_on_out_separators(g)
        self._draw_directional_arrows(g)
        self._draw_directional_names_and_summaries(g)

        return g


class SingleOriginIntersectionVehicleClassesDiagram(IntersectionDiagram):
    """
    Intersection diagram that draws only the ribbons for a single origin
    and additionally draws a table of length classes at the destination
    """

    _CLASS_TABLE_MARGIN = 0.015
    _CLASS_TABLE_STROKE_WIDTH = 0.00025
    _CLASS_TABLE_LABEL_RIGHT_PADDING = 0.0025

    _CARDINAL_POINTS_ANCHOR = {
        CardinalPoint.NORTH: "cb",  # center bottom
        CardinalPoint.SOUTH: "ct",  # center top
        CardinalPoint.WEST: "rm",  # right middle
        CardinalPoint.EAST: "lm",  # left middle
        CardinalPoint.NORTH_WEST: "rb",  # right bottom
        CardinalPoint.SOUTH_WEST: "rm",  # right middle
        CardinalPoint.NORTH_EAST: "lm",  # left middle
        CardinalPoint.SOUTH_EAST: "lt",  # left top
    }

    def __init__(
        self,
        origin: CardinalPoint,
        data: typing.Dict[CardinalPoint, typing.Dict[str, int]],
        data_dest_totals: typing.Dict[CardinalPoint, int],
        dimension: float,
        direction_names: typing.Optional[typing.Dict[CardinalPoint, str]] = None,
        vehicle_classes_names: typing.Dict[VehicleClasses, str] = None,
        texts: typing.Optional[typing.Dict[IntersectionDiagramText, str]] = None,
        options: typing.Optional[OriginDestinationDiagramOptions] = None,
    ):

        self._origin = origin
        self._vehicle_classes_data = data
        self._vehicle_classes_names = vehicle_classes_names or {}
        super_data = {} if not data else {origin: data_dest_totals}
        super().__init__(super_data, dimension, direction_names, texts, options)

    def _draw_cardinal_point_on_out_separators(self, g: shapes.Group) -> None:
        return

    def _draw_directional_names_and_summaries(self, g: shapes.Group) -> None:

        lbl_kwargs = {
            "boxStrokeColor": colors.darkgrey,
            "boxStrokeWidth": self._CLASS_TABLE_STROKE_WIDTH,
            "fontSize": self._LABELS_FONT_SIZE,
            "fontName": self._LABELS_FONT_NAME,
            "boxAnchor": "sw",
            "leading": self._LABELS_FONT_SIZE * 1.2,
        }

        heading_kwargs = dict(lbl_kwargs)
        heading_kwargs["fontName"] = self._LABELS_HEADING_FONT_NAME

        for cardinal_point in self._cardinal_points:

            if cardinal_point not in self._vehicle_classes_data:
                continue

            names_col_width = (
                max(
                    stringWidth(
                        self._vehicle_classes_names.get(name, name),
                        fontName=self._LABELS_FONT_NAME,
                        fontSize=self._LABELS_FONT_SIZE,
                    )
                    for name in self._vehicle_classes_data[cardinal_point].keys()
                )
                + self._CLASS_TABLE_LABEL_RIGHT_PADDING
            )

            values_col_width = (
                max(
                    stringWidth(
                        str(value),
                        fontName=self._LABELS_FONT_NAME,
                        fontSize=self._LABELS_FONT_SIZE,
                    )
                    for value in self._vehicle_classes_data[cardinal_point].values()
                )
                + self._CLASS_TABLE_LABEL_RIGHT_PADDING
            )

            if cardinal_point == self._origin:
                cardinal_point_y = -self._DIRECTIONAL_LABEL_MARGIN - max(
                    stringWidth(
                        str(v),
                        fontName=self._LABELS_FONT_NAME,
                        fontSize=self._LABELS_FONT_SIZE,
                    )
                    for v in self._data[self._origin].values()
                )
            else:
                cardinal_point_y = (
                    -self._DIRECTIONAL_ARROW_MARGIN - self._DIRECTIONAL_ARROW_HEIGHT
                )
            cardinal_point_y -= self._CLASS_TABLE_MARGIN

            panel_pos_start, panel_pos_end = self._panel_pos[PanelType.ON][
                cardinal_point
            ]
            cardinal_point_x = -(
                (panel_pos_end - panel_pos_start) / 2.0 + panel_pos_start
            )

            x, y = CardinalPointCoordinate(
                cardinal_point, (cardinal_point_x, cardinal_point_y)
            ).translated_point

            table_height = (
                len(self._vehicle_classes_data[cardinal_point].values()) + 1
            ) * lbl_kwargs["leading"]
            table_width = names_col_width + values_col_width

            anchor = self._CARDINAL_POINTS_ANCHOR[cardinal_point]
            if "c" in anchor:
                x -= table_width / 2.0
            elif "r" in anchor:
                x -= table_width
            if "m" in anchor:
                y -= table_height / 2.0
            elif "t" in anchor:
                y -= table_height

            # draw table data using labels
            for vehicle_class_name, value in reversed(
                self._vehicle_classes_data[cardinal_point].items()
            ):
                lbl_name = Label(x=x, y=y, width=names_col_width, **lbl_kwargs)
                lbl_name.setText(
                    self._vehicle_classes_names.get(
                        vehicle_class_name, vehicle_class_name
                    )
                )
                lbl_value = Label(
                    x=x + names_col_width,
                    y=y,
                    width=values_col_width,
                    textAnchor="end",
                    **lbl_kwargs,
                )
                lbl_value.setText(str(value))

                g.add(lbl_name)
                g.add(lbl_value)

                y += lbl_kwargs["leading"]

            # draw table heading using labels
            lbl_heading = Label(
                x=x, y=y, width=table_width, textAnchor="middle", **heading_kwargs
            )
            lbl_heading.setText(self._names.get(cardinal_point, cardinal_point.name))
            g.add(lbl_heading)
            y += lbl_kwargs["leading"]


class TimeStackedBarDiagramYValueAxis(YValueAxis):
    def _adjustAxisTicks(self):
        if self._tickValues[-1] < self._valueMax:
            self._tickValues.append(self._tickValues[-1] + self._valueStep)


class TimeStackedBarDiagramXCategoryAxis(XCategoryAxis):
    def _calcTickmarkPositions(self):
        self._tickValues = [
            t + 0.5 for t, name in enumerate(self.categoryNames) if name
        ]


class BaseMultiChartWidget(Widget, metaclass=ABCMeta):
    # TODO: color scheme?
    _COLORS = MAIN_COLOR_SCHEME
    _DEFAULT_FONT = _MAIN_FONT

    def __init__(self, width: float, height: float, series_names: typing.Sequence[str]):
        self._width = width
        self._height = height
        self._series_names = series_names

    def _get_legend_names(self) -> typing.List[str]:
        return [str(name) for name in self._series_names]

    def _get_legend_colors(self) -> typing.Sequence[str]:
        return self._COLORS

    def _get_legend(self) -> Legend:
        legend = Legend()
        legend.x = legend.y = 0
        legend.columnMaximum = len(self._series_names)
        legend.alignment = "right"
        legend.boxAnchor = "sw"
        legend.dxTextSpace = 1
        legend.dx = legend.dy = 5
        legend.swatchMarker = makeMarker(
            "FilledCircle", strokeColor=None, strokeWidth=0
        )
        legend.fontName = self._DEFAULT_FONT
        legend.fontSize = 7
        legend.deltay = 0

        legend_names = self._get_legend_names()
        legend_names_widths = [
            stringWidth(name, legend.fontName, legend.fontSize) for name in legend_names
        ]

        legend_names_with_line_breaks = []
        legend_names_line_widths = []
        for i, w in enumerate(legend_names_widths):
            if w > 140:
                last_word_pos = legend_names[i].rfind(" ")
                legend_names_with_line_breaks.append(
                    "\n".join(
                        [
                            legend_names[i][:last_word_pos],
                            legend_names[i][last_word_pos + 1 :],
                        ]
                    )
                )
                legend_names_line_widths.append(
                    stringWidth(
                        legend_names[i][:last_word_pos],
                        legend.fontName,
                        legend.fontSize,
                    )
                )
            else:
                legend_names_with_line_breaks.append(legend_names[i])
                legend_names_line_widths.append(w)

        legend.colorNamePairs = list(
            zip(self._get_legend_colors(), legend_names_with_line_breaks)
        )
        return legend

    @abstractmethod
    def _get_charts(
        self, legend_width: float, legend_height: float
    ) -> typing.Sequence[Widget]:
        pass

    def _draw(self) -> shapes.Group:
        legend = self._get_legend()
        legend_bounds = legend.getBounds()
        legend_w, legend_h = (
            legend_bounds[2] - legend_bounds[0],
            legend_bounds[3] - legend_bounds[1],
        )
        charts = self._get_charts(legend_w, legend_h)
        g = shapes.Group()
        for chart in charts:
            g.add(chart, "chart")
        g.add(legend, "legend")
        return g

    def draw(self) -> shapes.Group:
        g = self._draw()
        bounds = g.getBounds()
        if bounds:
            w, h = bounds[2] - bounds[0], bounds[3] - bounds[1]
            g.scale(self._width / w, self._height / h)
            g.translate(-bounds[0], -bounds[1])

        return g


class BaseChartWidget(BaseMultiChartWidget, metaclass=ABCMeta):
    @abstractmethod
    def _get_chart(self, legend_width: float, legend_height: float) -> Widget:
        pass

    def _get_charts(
        self, legend_width: float, legend_height: float
    ) -> typing.Sequence[Widget]:
        return [self._get_chart(legend_width, legend_height)]


@dataclass(frozen=True)
class OrderedChartDataAndShares:
    series_shares: typing.Sequence[float]
    series: typing.Sequence[any]
    series_groups: typing.Sequence[typing.Sequence[int]]
    series_colors: typing.Sequence[str]
    legend_names: typing.List[str]

    @classmethod
    def calculate(
        cls,
        series: typing.Sequence[any],
        series_names: typing.Sequence[str],
        series_colors: typing.Sequence[str],
        series_groups: typing.Optional[typing.Sequence[typing.Sequence[int]]] = None,
        data_total: typing.Optional[int] = None,
    ):
        if series_groups is None:
            series_groups = [range(len(series))]

        groups_for_series = cls._get_group_for_series(series, series_groups)
        series_shares = cls._get_series_shares(
            series, series_groups, groups_for_series, data_total
        )
        # Sort values, names and share according to the group and the shares
        (
            ordered_series_shares,
            ordered_series,
            ordered_series_names,
            ordered_series_colors,
            ordered_groups_for_series,
        ) = zip(
            *sorted(
                zip(
                    series_shares,
                    series,
                    series_names,
                    series_colors,
                    groups_for_series,
                ),
                key=lambda row: (row[4], -row[0]),
            )
        )

        ordered_series_groups = None
        if series_groups:
            ordered_series_groups = [[] for _ in series_groups]
            for series_idx, group in enumerate(ordered_groups_for_series):
                ordered_series_groups[group].append(series_idx)

        return cls(
            series_shares=ordered_series_shares,
            series=ordered_series,
            series_groups=ordered_series_groups,
            series_colors=ordered_series_colors,
            legend_names=cls._get_legend_names(
                ordered_series_shares, ordered_series_names
            ),
        )

    @classmethod
    def _get_group_for_series(
        cls,
        series: typing.Sequence[any],
        series_groups: typing.Sequence[typing.Sequence[int]],
    ) -> typing.List[int]:
        return [
            {
                series_idx: group
                for group, series_indices in enumerate(series_groups)
                for series_idx in series_indices
            }[series_idx]
            for series_idx in range(len(series))
        ]

    @classmethod
    def _get_series_shares(
        cls,
        series: typing.Sequence[any],
        series_groups: typing.Sequence[typing.Sequence[int]],
        groups_for_series: typing.List[int],
        data_total: typing.Optional[int] = None,
    ) -> typing.List[float]:
        sums = [sum(s) for s in series]
        group_sums = {
            group: sum([sums[idx] for idx in series_indices])
            for group, series_indices in enumerate(series_groups)
        }
        shares = []
        for series_idx, s in enumerate(sums):
            total = data_total
            if not total:
                total = group_sums[groups_for_series[series_idx]]
            if not total:
                shares.append(0)  # Better use NaN?
            else:
                shares.append(
                    round(
                        s / float(total) * 100,
                        1,
                    )
                )
        return shares

    @classmethod
    def _get_legend_names(
        cls,
        series_shares: typing.Sequence[float],
        series_names: typing.Sequence[str],
    ) -> typing.List[str]:
        return [
            " ".join([name, "–", str(share), "%"])
            for name, share in zip(series_names, series_shares)
        ]


class TimeStackedBarDiagram(BaseChartWidget):
    """
    A time diagram using stacked bars as y axis
    """

    # TODO: calculate bar widths and spacing manually to get a more miovision like look

    def __init__(
        self,
        timestamps: typing.Sequence[datetime.datetime],
        series: typing.Sequence[typing.Sequence[int]],
        series_names: typing.Sequence[str],
        series_colors: typing.Sequence[str],
        width: float,
        height: float,
        series_groups: typing.Optional[typing.Sequence[typing.Sequence[int]]] = None,
        data_total: typing.Optional[int] = None,
        max_value: typing.Optional[int] = None,
        date_format: typing.Optional[
            typing.Callable[[datetime.datetime, typing.Optional[str]], str]
        ] = None,
    ):
        super().__init__(width, height, series_names)
        self._timestamps = timestamps
        self._series = series
        self._series_groups = (
            [group for group in series_groups if group]
            if series_groups is not None
            else None
        )
        self._max_value = max_value
        self._date_format = date_format
        self._ordered_chart_data = OrderedChartDataAndShares.calculate(
            self._series,
            self._series_names,
            series_colors,
            self._series_groups,
            data_total,
        )

    def _get_legend_names(self) -> typing.List[str]:
        return self._ordered_chart_data.legend_names

    def _get_legend_colors(self) -> typing.Sequence[str]:
        return self._ordered_chart_data.series_colors

    def _get_chart(self, legend_width: float, legend_height: float) -> VerticalBarChart:
        chart = VerticalBarChart()

        chart.data = self._ordered_chart_data.series
        if (
            self._ordered_chart_data.series_groups
            and len(self._ordered_chart_data.series_groups) > 1
        ):
            chart.seriesOrder = self._ordered_chart_data.series_groups
            chart.barSpacing = 1

        for i in range(len(self._ordered_chart_data.series_colors)):
            chart.bars[i].strokeWidth = 0
            chart.bars[i].strokeColor = None
            chart.bars[i].fillColor = self._ordered_chart_data.series_colors[i]

        chart.valueAxis = TimeStackedBarDiagramYValueAxis()
        chart.valueAxis.visibleGrid = 1
        chart.valueAxis.strokeColor = None
        chart.valueAxis.strokeWidth = 0
        chart.valueAxis.valueMin = 0
        if self._max_value:
            chart.valueAxis.valueMax = int(
                round(self._max_value * 1.05)
            )  # Add 5% buffer to scale
        chart.valueAxis.gridStrokeColor = colors.lightgrey
        chart.valueAxis.labels.fillColor = colors.darkgrey
        chart.valueAxis.labels.fontName = self._DEFAULT_FONT
        chart.valueAxis.labels.fontSize = 8
        if not self._ordered_chart_data.series[0]:
            chart.valueAxis.valueMin = 0
            chart.valueAxis.valueMax = 0

        chart.categoryAxis = TimeStackedBarDiagramXCategoryAxis()
        chart.categoryAxis.visibleTicks = 1
        chart.categoryAxis.loPad = 10
        chart.categoryAxis.strokeColor = colors.lightgrey
        chart.categoryAxis.labels.fillColor = colors.darkgrey
        chart.categoryAxis.labels.fontName = self._DEFAULT_FONT
        chart.categoryAxis.labels.fontSize = 7
        chart.categoryAxis.labels.textAnchor = "middle"
        chart.categoryAxis.tickShift = True
        chart.categoryAxis.labels.dx = chart.categoryAxis.loPad
        chart.categoryAxis.style = (
            "mixed"
            if self._ordered_chart_data.series_groups
            and len(self._ordered_chart_data.series_groups) > 1
            else "stacked"
        )

        # Calculate chart sizes
        # The chart.x position does not include the ticks and the labels.
        # To compensate this, we need to know the highest Y axis value,
        # calculate its string width and add it
        # (plus the width of an additional padding character) together
        # with the tick size to the legend.
        max_value_str = (
            str(
                max(
                    [
                        sum([s[i] for s in self._series])
                        for i in range(len(self._ordered_chart_data.series[0]))
                    ]
                )
            )
            if self._ordered_chart_data.series[0]
            else ""
        )
        chart.x = (
            legend_width
            + chart.valueAxis.tickLeft
            + stringWidth(
                max_value_str + "0",
                chart.valueAxis.labels.fontName,
                chart.valueAxis.labels.fontSize,
            )
        )
        # Height calculation does not take into account the height of
        # the ticks and the tick labels.
        # But we are fine with that since we don't need to vertically place
        # any further item after the chart.
        chart.y = 0
        chart.height = self._height
        # This will probably still not be the correct width
        # since labels of the X axis might
        # exceed the chart at the right, which is not taken into account.
        # But we are fine with that since we don't need to horizontally place
        # any further items after the chart.
        chart.width = self._width - chart.x

        # determine and set the category names
        data_day_span = (
            False
            if not self._timestamps
            else self._timestamps[0].day != self._timestamps[-1].day
        )
        max_category_names = int(
            chart.width
            / stringWidth(
                "00:00   ",
                chart.categoryAxis.labels.fontName,
                chart.categoryAxis.labels.fontSize,
            )
        )
        label_step = math.ceil(len(self._timestamps) / max_category_names)
        chart.categoryAxis.categoryNames = [
            (
                ""
                if i % label_step
                else (
                    self._date_format(t, "H:i\nD")
                    if data_day_span
                    and (
                        i == 0 or t.day != self._timestamps[i - max_category_names].day
                    )
                    else self._date_format(t, "H:i")
                )
            )
            for i, t in enumerate(self._timestamps)
        ]

        return chart


class SpeedBinStackedBarDiagram(BaseChartWidget):
    """
    A speed bins diagram using stacked bars as y axis
    """

    def __init__(
        self,
        timestamps: typing.Sequence[datetime.datetime],
        series: typing.Sequence[typing.Sequence[int]],
        series_names: typing.Sequence[str],
        width: float,
        height: float,
    ):
        super().__init__(width, height, series_names)
        self._timestamps = timestamps
        self._series = series

        self._series_shares = self._get_series_shares()
        # sort values, names and share according to the shares
        self._series_shares, self._series, self._series_names = zip(
            *sorted(
                zip(self._series_shares, self._series, self._series_names),
                key=operator.itemgetter(0),
                reverse=True,
            )
        )

    def _get_series_shares(self) -> typing.List[float]:
        sums = [sum(filter(None, s)) for s in self._series]
        total = sum(sums)
        if not total:
            return sums
        return [round(s / float(total) * 100, 1) for s in sums]

    def _get_chart(self, legend_width: float, legend_height: float) -> VerticalBarChart:
        chart = VerticalBarChart()

        chart.data = self._series

        chart.barSpacing = 5
        chart.barWidth = 5
        chart.barLabelFormat = "%s"
        chart.barLabels.nudge = 5
        chart.barLabels.fontName = self._DEFAULT_FONT
        chart.barLabels.fontSize = 5

        chart.bars.strokeColor = None
        chart.bars.strokeWidth = 0
        for i in range(15):
            chart.bars[i].fillColor = self._COLORS[i]

        chart.valueAxis = TimeStackedBarDiagramYValueAxis()
        chart.valueAxis.visibleGrid = 1
        chart.valueAxis.strokeColor = None
        chart.valueAxis.strokeWidth = 0
        chart.valueAxis.valueMin = 0
        chart.valueAxis.gridStrokeColor = colors.lightgrey
        chart.valueAxis.labels.fillColor = colors.darkgrey
        chart.valueAxis.labels.fontName = self._DEFAULT_FONT
        chart.valueAxis.labels.fontSize = 8
        if not self._series[0]:
            chart.valueAxis.valueMin = 0
            chart.valueAxis.valueMax = 0

        chart.categoryAxis = TimeStackedBarDiagramXCategoryAxis()
        chart.categoryAxis.visibleTicks = 0
        chart.categoryAxis.loPad = 10
        chart.categoryAxis.strokeColor = colors.lightgrey
        chart.categoryAxis.labels.fillColor = colors.darkgrey
        chart.categoryAxis.labels.fontName = self._DEFAULT_FONT
        chart.categoryAxis.labels.fontSize = 7
        chart.categoryAxis.labels.textAnchor = "middle"
        chart.categoryAxis.tickShift = False
        chart.categoryAxis.labels.dx = chart.categoryAxis.loPad
        chart.categoryAxis.labels.dy = -6
        # chart.categoryAxis.style = 'stacked'
        chart.categoryAxis.labelAxisMode = "low"
        chart.categoryAxis.categoryNames = self._timestamps

        chart.x = 0
        chart.y = legend_height + 20
        chart.height = self._height - chart.y
        chart.width = self._width
        return chart


class TimeLineChartDiagram(BaseChartWidget):
    """
    A timeline chart diagram
    """

    def __init__(
        self,
        timestamps: typing.Sequence[datetime.datetime],
        series: typing.Sequence[typing.Sequence[int]],
        series_names: typing.Sequence[str],
        width: float,
        height: float,
        labels_count: int = 20,
    ):
        super().__init__(width, height, series_names)
        self._timestamps = timestamps
        self._series = series
        self._series_shares = self._get_series_shares()
        self._labels_count = labels_count

    def _get_series_shares(self) -> typing.List[float]:
        sums = []
        for di, direction in enumerate(self._series):
            direction_sums = {}
            for s in direction:
                for ki, k in enumerate(s):
                    ts = int(self._timestamps[di][ki].strftime("%s"))
                    if ts in direction_sums:
                        direction_sums[ts] += k
                    else:
                        direction_sums[ts] = k
            sums.append(list(direction_sums.items()))
        return sums

    def date_formatter(self, val):
        dt = datetime.datetime.utcfromtimestamp(val).strftime("%d.%m.%Y %H:%M:%S")
        return dt

    def _get_value_steps(self, max_items=20):
        timestamps = []
        for i in self._timestamps:
            for j in i:
                ts = int(j.strftime("%s"))
                if ts not in timestamps:
                    timestamps.append(ts)
        timestamps.sort()
        if max_items == 0:
            return timestamps
        min_ts, max_ts = (timestamps[0], timestamps[-1]) if timestamps else 0, 0
        steps = int((max_ts - min_ts) / max_items)
        if not steps:
            return timestamps
        return [i for i in range(min_ts, max_ts, int((max_ts - min_ts) / max_items))]

    def _get_chart(self, legend_width: float, legend_height: float) -> LinePlot:
        chart = LinePlot()
        chart.data = self._get_series_shares()

        for i in range(15):
            chart.lines[i].strokeColor = self._COLORS[i]

        chart.yValueAxis.visibleGrid = 1
        chart.yValueAxis.visibleAxis = 0
        chart.yValueAxis.visibleTicks = 0
        chart.yValueAxis.labels.fontName = self._DEFAULT_FONT
        chart.yValueAxis.labels.fontSize = 7
        chart.yValueAxis.labelTextFormat = "%0.0f"
        chart.yValueAxis.strokeWidth = 0
        chart.yValueAxis.gridStrokeWidth = 0.25
        chart.yValueAxis.labels.rightPadding = 5
        chart.yValueAxis.maximumTicks = 15
        chart.yValueAxis.rangeRound = "both"
        chart.yValueAxis.avoidBoundFrac = 0.1
        chart.yValueAxis.labels.dx = 3
        chart.yValueAxis.forceZero = 1
        chart.yValueAxis.visible = 1
        chart.yValueAxis.strokeColor = colors.black
        chart.yValueAxis.labelTextScale = 1
        chart.yValueAxis.labels.fillColor = colors.black

        chart.xValueAxis.labels.fontName = self._DEFAULT_FONT
        chart.xValueAxis.labels.fontSize = 7
        chart.xValueAxis.visibleAxis = 1
        chart.xValueAxis.visibleTicks = 1
        chart.xValueAxis.visibleGrid = 0
        chart.xValueAxis.labels.angle = 90
        chart.xValueAxis.labels.rightPadding = 2
        chart.xValueAxis.labels.dy = -50
        chart.xValueAxis.valueSteps = self._get_value_steps(self._labels_count)
        chart.xValueAxis.labelTextFormat = self.date_formatter
        chart.xValueAxis.valueStep = 3600

        chart.x = 0
        chart.y = legend_height + 100
        chart.height = self._height - chart.y
        chart.width = self._width
        return chart


class VehicleClassPieDiagram(BaseMultiChartWidget):
    """
    A pie diagram for vehicle classes
    """

    _CHART_RIGHT_MARGIN = 20
    _OTHER_DATA_COLOR = MAIN_COLOR_SCHEME[-1]

    def __init__(
        self,
        timestamps: typing.Sequence[datetime.datetime],
        series: typing.Sequence[typing.Sequence[int]],
        series_names: typing.Sequence[str],
        series_colors: typing.Sequence[str],
        width: float,
        height: float,
        series_groups: typing.Optional[typing.Sequence[typing.Sequence[int]]] = None,
        data_total: typing.Optional[int] = None,
        date_format: typing.Optional[
            typing.Callable[[datetime.datetime, typing.Optional[str]], str]
        ] = None,
    ):
        super().__init__(width, height, series_names)
        self._timestamps = timestamps
        self._series = series
        self._series_groups = (
            [group for group in series_groups if group]
            if series_groups is not None
            else [range(len(self._series))]
        )
        self._date_format = date_format
        self._ordered_chart_data = OrderedChartDataAndShares.calculate(
            self._series, series_names, series_colors, self._series_groups, data_total
        )

        self._other_data_share = {}
        for i, group in enumerate(self._ordered_chart_data.series_groups):
            self._other_data_share[i] = round(
                100.0
                - sum(
                    [
                        self._ordered_chart_data.series_shares[series_idx]
                        for series_idx in group
                    ]
                ),
                1,
            )

    def _get_legend_names(self) -> typing.List[str]:
        legend_names = []
        for i, group in enumerate(self._ordered_chart_data.series_groups):
            for series_idx in group:
                legend_names.append(self._ordered_chart_data.legend_names[series_idx])
            if self._other_data_share[i]:
                legend_names.append(_("Other – {} %").format(self._other_data_share[i]))
        return legend_names

    def _get_legend_colors(self) -> typing.Sequence[str]:
        legend_colors = []
        for i, group in enumerate(self._ordered_chart_data.series_groups):
            for series_idx in group:
                legend_colors.append(self._ordered_chart_data.series_colors[series_idx])
            if self._other_data_share[i]:
                legend_colors.append(self._OTHER_DATA_COLOR)
        return legend_colors

    def _get_legend(self) -> Legend:
        legend = super()._get_legend()
        legend.x = (self._height + self._CHART_RIGHT_MARGIN) * len(
            self._ordered_chart_data.series_groups
        ) + self._CHART_RIGHT_MARGIN
        legend.columnMaximum = max(
            [
                len(group) + int(bool(self._other_data_share[i]))
                for i, group in enumerate(self._ordered_chart_data.series_groups)
            ]
        )
        return legend

    def _get_charts(
        self, legend_width: float, legend_height: float
    ) -> typing.Sequence[Pie]:
        charts = []
        for chart_no, group in enumerate(self._ordered_chart_data.series_groups):
            chart = Pie()
            chart.strokeWidth = 1
            chart.slices.strokeColor = self._ordered_chart_data.series_colors[group[0]]
            chart.slices.strokeWidth = 1
            chart.data = [
                self._ordered_chart_data.series_shares[series_idx]
                for series_idx in group
            ]

            for i, series_idx in enumerate(group):
                chart.slices[i].fillColor = self._ordered_chart_data.series_colors[
                    series_idx
                ]

            other_data = self._other_data_share[chart_no]
            if other_data:
                chart.data.append(other_data)
                chart.slices[i + 1].fillColor = self._OTHER_DATA_COLOR
                if other_data > chart.data[0]:
                    chart.slices.strokeColor = self._OTHER_DATA_COLOR

            chart.height = self._height
            chart.width = self._height
            chart.y = 0
            chart.x = chart_no * (chart.width + self._CHART_RIGHT_MARGIN)
            charts.append(chart)
        return charts

    def draw(self) -> shapes.Group:
        g = self._draw()
        bounds = g.getBounds()
        if bounds:
            g.translate(-bounds[0], -bounds[1])
        return g


class ReportTableWidget(TableWidget):
    _DEFAULT_FONT = _MAIN_FONT

    def __init__(
        self,
        timestamps: typing.Sequence[datetime.datetime],
        series: typing.Sequence[typing.Sequence[int]],
        series_names: typing.Sequence[str],
        width: float,
        height: float,
        date_format: typing.Optional[
            typing.Callable[[datetime.datetime, typing.Optional[str]], str]
        ] = None,
        header_frame_height: int = 0,
        footer_frame_height: int = 0,
        x: int = 0,
        y: int = 0,
        first_col_width: int = 100,
        first_row_height: int = 120,
        col_shift: int = 0,
        first_col_shift: int = 0,
        first_row_shift: int = 0,
        extended_timestamps: str = "",
        capitalize_header: bool = False,
    ):
        self._timestamps = timestamps
        self._series = series
        self._series_names = series_names
        self._width = width
        self._height = height
        self._date_format = date_format
        self._header_frame_height = header_frame_height
        self._first_col_width = first_col_width
        self._first_row_height = first_row_height
        self._first_col_shift = first_col_shift
        self._first_row_shift = first_row_shift
        self._col_shift = col_shift
        self._capitalize_header = capitalize_header
        self._extended_timestamps = extended_timestamps

        self.x = x
        self.y = y
        self.width = width
        self.height = height
        self.borderStrokeColor = colors.black
        self.fillColor = None
        self.borderStrokeWidth = 0.5
        self.horizontalDividerStrokeColor = colors.black
        self.verticalDividerStrokeColor = colors.black
        self.horizontalDividerStrokeWidth = 0.5
        self.verticalDividerStrokeWidth = 0.25
        self.dividerDashArray = None
        self.boxAnchor = "nw"
        self.fontName = self._DEFAULT_FONT
        self.fontSize = 8
        self.fontColor = colors.black
        self.alignment = "right"
        self.textAnchor = "start"
        self.data = self._get_data()

    def draw(self):
        """returns a group of shapes"""
        g = shapes.Group()

        # overall border and fill
        if self.borderStrokeColor or self.fillColor:  # adds border and filling color
            rect = shapes.Rect(self.x, self.y, self.width, self.height)
            rect.fillColor = self.fillColor
            rect.strokeColor = self.borderStrokeColor
            rect.strokeWidth = self.borderStrokeWidth
            g.add(rect)

        rows = len(self.data)
        cols = len(self.data[0])
        vertical_translate_height = 728 - self._header_frame_height
        row_step = (self.height - self._first_row_height) / float(rows)
        col_step = (self.width - self._first_col_width) / float(cols)
        # draw the grid
        if self.horizontalDividerStrokeColor:
            for i in range(rows):  # make horizontal lines
                x1 = self.x
                x2 = self.x + self.width
                y = self.y + (row_step * i)
                line = shapes.Line(x1, y, x2, y)
                line.strokeDashArray = self.dividerDashArray
                line.strokeWidth = self.horizontalDividerStrokeWidth
                line.strokeColor = self.horizontalDividerStrokeColor
                g.add(line)
        if self.verticalDividerStrokeColor:
            for i in range(cols):  # make vertical lines
                x = self.x
                if i > 0:
                    x = self.x + self._first_col_width + (col_step * i)
                y1 = self.y
                y2 = self.y + self.height
                line = shapes.Line(x, y1, x, y2)
                line.strokeDashArray = self.dividerDashArray
                line.strokeWidth = self.verticalDividerStrokeWidth
                line.strokeColor = self.verticalDividerStrokeColor
                g.add(line)

        self.data.reverse()

        for j, row in enumerate(self.data):
            for i, column_text in enumerate(row):
                column_text = str(column_text)
                if self._capitalize_header:
                    column_text = column_text.capitalize()
                if column_text:
                    y = self.y + (j + 0.5) * row_step - 0.5 * self.fontSize
                    x = self.x + self._first_col_shift
                    if i > 0:
                        x = sum(
                            [
                                self.x,
                                self._first_col_shift,
                                self._first_col_width,
                                (i * col_step),
                            ]
                        )
                    if i > 1 and j != len(self.data) - 1 and self._col_shift:
                        x = x - self._col_shift
                    if j == len(self.data) - 1:
                        x = x + self._first_row_shift
                    s = shapes.String(
                        x,
                        y,
                        column_text,
                        fontName=self.fontName,
                        fontSize=self.fontSize,
                        fillColor=self.fontColor,
                        textAnchor=self.textAnchor,
                    )
                    if j == len(self.data) - 1:
                        # Draw header of the table and rotate it at 90 degree
                        s.x = s.y = 0
                        # Need to create subgroup for staff rotation
                        gg = shapes.Group()
                        gg.add(s)
                        gg.rotate(-90)
                        gg.translate(-vertical_translate_height, x)
                        g.add(gg)
                    else:
                        # Draw normal rows
                        g.add(s)
        return g


class VehicleClassTable(ReportTableWidget):
    """
    A table for vehicle classes
    """

    def _format_data(self, data):
        if isinstance(data, float):
            return "{:.1f}".format(data)
        return data

    def _get_data(self) -> typing.List[list]:
        data = [["DATE"] + list(self._series_names)]
        for num, timestamp in enumerate(self._timestamps):
            data.append(
                [
                    (
                        timestamp.strftime("%d %b %Y %H:%M:%S")
                        if not self._date_format
                        else self._date_format(timestamp)
                    )
                ]
                + [self._format_data(i[num]) for i in self._series]
            )
        return data


class ExtendedVehicleClassTable(ReportTableWidget):
    """
    An extended table for vehicle classes
    """

    def _format_data(self, data):
        if isinstance(data, float):
            return "{:.1f}".format(data)
        return data

    def _get_data(self) -> typing.List[list]:
        data = [["DATE"] + list(self._series_names)]
        timestamps = []
        for num, timestamp in enumerate(self._timestamps):
            if self._extended_timestamps:
                t_date = timestamp.date()
                if t_date not in timestamps:
                    data.append(
                        [
                            (
                                timestamp.strftime("%d %b %Y")
                                if not self._date_format
                                else self._date_format(timestamp)
                            )
                        ]
                    )
                    timestamps.append(t_date)
                data.append(
                    [
                        "{} - {}".format(
                            timestamp.strftime("%H:%M:%S"),
                            (
                                pd.date_range(
                                    start=timestamp,
                                    periods=2,
                                    freq=self._extended_timestamps,
                                )[1].strftime("%H:%M:%S")
                                if not self._date_format
                                else self._date_format(timestamp)
                            ),
                        )
                    ]
                    + [self._format_data(i[num]) for i in self._series]
                )
            else:
                data.append(
                    [
                        (
                            timestamp.strftime("%d %b %Y %H:%M:%S")
                            if not self._date_format
                            else self._date_format(timestamp)
                        )
                    ]
                    + [self._format_data(i[num]) for i in self._series]
                )
        return data


class SpeedFigureTable(ReportTableWidget):
    """
    A table for speed figures
    """

    def __init__(self, *args, **kwargs):
        self._speed_metric = kwargs.pop("speed_metric", "km/h")
        super().__init__(*args, **kwargs)

    def _format_data(self, data):
        return "{:10.1f} {}".format(data, self._speed_metric)

    def _get_data(self) -> typing.List[list]:
        data = [[""] + list(self._series_names)]
        for num, direction in enumerate(self._timestamps):
            data.append(
                [direction, self._series[0][num]]
                + [self._format_data(i[num]) for i in self._series[1:]]
            )
        return data
