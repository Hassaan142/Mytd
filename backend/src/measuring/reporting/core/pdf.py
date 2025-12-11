# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import datetime
import sys
import typing
from abc import ABC, abstractmethod
from copy import deepcopy
from html import escape
from io import BytesIO

import cv2
import numpy as np
import pytz
from django.utils import timezone
from django.utils.formats import date_format, time_format
from django.utils.translation import gettext_lazy as _
from reportlab.graphics.shapes import Drawing
from reportlab.graphics.widgetbase import Widget
from reportlab.lib import colors
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.styles import ParagraphStyle, StyleSheet1, getSampleStyleSheet
from reportlab.lib.units import cm, inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Flowable,
    Frame,
    FrameBreak,
    Image,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Table,
    TableStyle,
)
from reportlab.platypus.flowables import NullDraw, Spacer

from measuring.reporting.core.base import (
    WEEKDAY_STR_MAP,
    ReportConfiguration,
    ReportCreator,
    ReportMeasuringSite,
    VehicleClasses,
    Weekdays,
)
from measuring.reporting.core.drawings import (
    MAIN_COLOR_SCHEME,
    CardinalPoint,
    ExtendedVehicleClassTable,
    IntersectionDiagram,
    SingleOriginIntersectionVehicleClassesDiagram,
    SpeedBinStackedBarDiagram,
    SpeedFigureTable,
    TimeLineChartDiagram,
    TimeStackedBarDiagram,
    VehicleClassPieDiagram,
    VehicleClassTable,
)

__all__ = [
    "create_pdf_report",
    "ReportPage",
    "BaseIntersectionDiagramPage",
    "IntersectionDiagramPage",
    "SpeedFiguresDiagramData",
    "SpeedFigureTablePage",
    "SpeedBinsDiagramPage",
    "TimeLineChartPage",
    "SingleOriginIntersectionVehicleClassesDiagramPage",
    "VehicleClassesTimeDiagramData",
    "VehicleClassesTimeDiagramPage",
    "CardinalPoint",
    "TimeLineChartData",
    "VehicleClassesPieDiagramPage",
    "ExtendedVehicleClassesTablePage",
    "ExtendedVehicleClassesDailyTablePage",
    "VehicleClassesTablePage",
    "ExtendedDailyTablePage",
    "VehicleCountByClassTablePage",
    "PedestrianPolygonSnapshotPage",
]

from utils.datetime import filter_iso_weekdays_in_period

_DEBUG = 0

REPORT_FOOTER_FONT_SIZE = 6

REPORT_LOGO_MAX_WIDTH = 140

VEHICLE_CLASSES_COLORS = {
    VehicleClasses.CAR: MAIN_COLOR_SCHEME[0],
    VehicleClasses.BICYCLE: MAIN_COLOR_SCHEME[1],
    VehicleClasses.MOTORBIKE: MAIN_COLOR_SCHEME[2],
    VehicleClasses.CAR_W_TRAILER: MAIN_COLOR_SCHEME[3],
    VehicleClasses.TRANSPORTER_W_WINDOW: MAIN_COLOR_SCHEME[4],
    VehicleClasses.TRANSPORTER_WO_WINDOW: MAIN_COLOR_SCHEME[5],
    VehicleClasses.TRUCK: MAIN_COLOR_SCHEME[6],
    VehicleClasses.TRUCK_W_TRAILER: MAIN_COLOR_SCHEME[7],
    VehicleClasses.SEMI_TRAILER_TRUCK: MAIN_COLOR_SCHEME[8],
    VehicleClasses.BUS: MAIN_COLOR_SCHEME[9],
    VehicleClasses.PEDESTRIAN: MAIN_COLOR_SCHEME[13],
    # US classes
    VehicleClasses.PASSENGER_CAR: MAIN_COLOR_SCHEME[0],
    VehicleClasses.LIGHT_TRUCK: MAIN_COLOR_SCHEME[6],
    VehicleClasses.SINGLE_UNIT_TRUCK: MAIN_COLOR_SCHEME[4],
    VehicleClasses.COMBINATION_UNIT_TRUCK: MAIN_COLOR_SCHEME[7],
    # Vehicle groups
    VehicleClasses.VEHICLE_GROUP_1: MAIN_COLOR_SCHEME[10],
    VehicleClasses.VEHICLE_GROUP_2: MAIN_COLOR_SCHEME[11],
    VehicleClasses.VEHICLE_GROUP_3: MAIN_COLOR_SCHEME[12],
}

pdfmetrics.registerFont(TTFont("DejaVuSans", "DejaVuSans.ttf"))

sample_styles = getSampleStyleSheet()
styles = stylesheet = StyleSheet1()
styles.add(
    ParagraphStyle(
        "title",
        sample_styles["Title"],
        alignment=TA_LEFT,
        textColor=colors.darkgray,
        fontName="DejaVuSans",
    )
)
styles.add(
    ParagraphStyle(
        "heading",
        sample_styles["Heading2"],
        textColor=HexColor("#1472BB"),
        textTransform="uppercase",
        fontName="DejaVuSans",
    )
)
styles.add(
    ParagraphStyle(
        "footer",
        sample_styles["Normal"],
        alignment=TA_CENTER,
        fontSize=REPORT_FOOTER_FONT_SIZE,
        leading=REPORT_FOOTER_FONT_SIZE * 1.2,
        fontName="DejaVuSans",
    )
)
styles.add(
    ParagraphStyle(
        "configuration", sample_styles["Normal"], fontName="DejaVuSans", fontSize=8
    )
)
styles.add(
    ParagraphStyle(
        "creator", sample_styles["Normal"], fontName="DejaVuSans", fontSize=8
    )
)


class NoCloseWrapper:
    def __init__(self, file):
        self.file = file

    def __getattr__(self, attr):
        # Delegate attribute access to the wrapped file object
        return getattr(self.file, attr)

    def close(self):
        # Override the close method to do nothing
        pass


def _get_frame_size(frame: Frame) -> typing.Tuple[float, float]:
    """returns the effective size of a frame"""
    return (
        frame.width - frame.leftPadding - frame.rightPadding,
        frame.height - frame.bottomPadding - frame.topPadding,
    )


def _get_scaled_image_flowable_from_img_file(
    img_f: typing.BinaryIO,
    width: float,
    height: float,
    preserve_ratio: typing.Optional[float] = None,
) -> Image:
    """
    wraps image file to flowable and resizes it according to the provided
    width and height ratio
    """
    img_f_read_pos = img_f.tell()
    img = Image(NoCloseWrapper(img_f))
    img_f.seek(img_f_read_pos)

    if not preserve_ratio:
        img.drawWidth = width
        img.drawHeight = height
    else:
        h_ratio = img.imageHeight / float(height)
        w_ratio = img.imageWidth / float(width)
        if h_ratio > 1 or w_ratio > 1:
            if h_ratio > w_ratio:
                img.drawHeight = height
                img.drawWidth = img.imageWidth / h_ratio
            elif w_ratio > h_ratio:
                img.drawWidth = width
                img.drawHeight = img.imageHeight / w_ratio
            else:
                img.drawWidth = width
                img.drawHeight = height
    return img


class ReportPage(ABC):
    """
    ABC that wraps ReportLab's page template functionality.
    It bundles a page template and additional flowables and frames for that
    template.
    """

    _FRAME_DEFAULT_PADDING = 6

    _FOOTER_PARA_FORMAT_STRING = """
    <para>
        <i>{generated_by}</i>
        <br />
        <strong>
            <FONT face="DejaVuSans" color=black>powered by </FONT>
            <FONT face="DejaVuSans" color="#1472BB">www.datacollect.com</FONT>
        </strong>
    </para>"""

    _FOOTER_FRAME_HEIGHT = 0

    _HEADER_SITE_PARA_FORMAT_STRING = """
        <para>
            {header_title}
            <FONT face="DejaVuSans" size={site_name_font_size} color=darkgreen>
                {site_name}
            </FONT>
        </para>
    """

    _HEADER_TABLE_LEFT_PADDING = _HEADER_TABLE_RIGHT_PADDING = 6

    _HEADER_TABLE_STYLE = [
        (
            "VALIGN",
            (0, 0),
            (-1, -1),
            "TOP",
        ),
        (
            "LEFTPADDING",
            (0, 0),
            (-1, -1),
            _HEADER_TABLE_LEFT_PADDING,
        ),
        (
            "RIGHTPADDING",
            (0, 0),
            (-1, -1),
            _HEADER_TABLE_RIGHT_PADDING,
        ),
        ("ALIGN", (0, 0), (0, -1), "LEFT"),
        ("ALIGN", (1, 0), (1, -1), "CENTER"),
        ("ALIGN", (2, 0), (2, -1), "RIGHT"),
        (
            "SPAN",
            (2, 1),
            (2, -1),
        ),
        (
            "SPAN",
            (0, 1),
            (1, 1),
        ),
        (
            "SPAN",
            (0, 2),
            (1, 2),
        ),
        (
            "BOTTOMPADDING",
            (0, 2),
            (-1, 2),
            0,
        ),
        (
            "TOPPADDING",
            (0, 3),
            (-1, 3),
            0,
        ),
    ]

    _HEADER_FRAME_HEIGHT = 0

    if _DEBUG:
        _HEADER_TABLE_STYLE.insert(
            0,
            ("GRID", (0, 0), (-1, -1), 1, colors.grey),
        )

    _COORDINATES_PARA_FORMAT_STRING = (
        '<para align="{align}" fontSize="7">'
        '<FONT face="DejaVuSans">{coordinates_text}: '
        "<strong>{coordinates}</strong></FONT><br />"
        "</para>"
    )

    _CONFIGURATION_PARA_FORMAT_STRING = """
    <para align="{align}" fontSize="8">
        <FONT face="DejaVuSans" color=black>{period} ({time_frame})</FONT><br />
        <FONT face="DejaVuSans">{weekdays}</FONT><br />
        <FONT face="DejaVuSans">{vehicle_classes}</FONT>
    </para>"""

    _CREATOR_PARA_FORMAT_STRING = """
    <para align="{align}" fontSize="8">
        <FONT face="DejaVuSans"><strong>{name}</strong>
        {br_and_address}<br />
        {email}{br_and_phone}</FONT>
    </para>"""

    def __eq__(self, other: ReportPage) -> bool:
        if isinstance(other, self.__class__):
            return self.__dict__ == other.__dict__
        return False

    @abstractmethod
    def _get_content_story(self, frame: Frame, **kwargs) -> typing.List[Flowable]:
        """return Flowable objects for this page"""

    def _on_page(self, canvas, doc):  # noqa: B027
        """callback function called by ReportLab when a new page starts"""

    def _get_footer_story_and_frame(
        self, doc: BaseDocTemplate
    ) -> typing.Tuple[Frame, typing.List[Flowable]]:
        dt_now = timezone.localtime()
        p = Paragraph(
            self._FOOTER_PARA_FORMAT_STRING.format(
                generated_by=_("Generated by %(by)s on %(on)s at %(at)s")
                % {
                    "by": (
                        '<FONT face="DejaVuSans"'
                        ' color="#1472BB">www.mytrafficdata2.com</FONT>'
                    ),
                    "on": date_format(dt_now),
                    "at": time_format(dt_now),
                },
            ),
            styles["footer"],
        )

        footer_frame_top_padding = footer_frame_bottom_padding = (
            self._FRAME_DEFAULT_PADDING
        )
        footer_para_height = p.wrap(doc.height, doc.width)[1]
        footer_frame_height = (
            footer_para_height + footer_frame_top_padding + footer_frame_bottom_padding
        )
        footer_frame_y = doc.bottomMargin
        self._FOOTER_FRAME_HEIGHT = footer_frame_height

        return Frame(
            doc.leftMargin,
            footer_frame_y,
            doc.width,
            footer_frame_height,
            id="FOOTER",
            bottomPadding=footer_frame_bottom_padding,
            topPadding=footer_frame_top_padding,
            showBoundary=_DEBUG,
        ), [p]

    def _get_header_story_and_frame(
        self,
        doc: BaseDocTemplate,
        creator: ReportCreator,
        site: ReportMeasuringSite,
        configuration: ReportConfiguration,
    ) -> typing.Tuple[Frame, typing.List[Flowable]]:

        table_col_padding_total = (
            self._HEADER_TABLE_LEFT_PADDING + self._HEADER_TABLE_RIGHT_PADDING
        )
        avg_col_width = doc.width / 3.0 - table_col_padding_total
        # scale to ratio 1 using available width as limitation
        logo_img = None
        if (
            creator.logo_f
            and getattr(creator.logo_f, "file", None)
            and getattr(creator.logo_f, "size", None)
        ):
            creator.logo_f.seek(0)
            logo_width = min(avg_col_width, REPORT_LOGO_MAX_WIDTH)
            logo_img = _get_scaled_image_flowable_from_img_file(
                creator.logo_f,
                logo_width,
                logo_width,
                preserve_ratio=True,
            )
            logo_img.hAlign = "RIGHT"
            logo_img.spaceAfter = 10

        creator_para = Paragraph(
            self._CREATOR_PARA_FORMAT_STRING.format(
                align="RIGHT",
                name=creator.name,
                br_and_address=(
                    ""
                    if not creator.address_str
                    else "<br />" + creator.address_str.replace("\n", "<br />")
                ),
                email=creator.email,
                br_and_phone="" if not creator.phone else "<br />" + creator.phone,
            ),
            styles["creator"],
        )

        # determine the column width for the creator / logo data
        logo_width = 0 if logo_img is None else logo_img.drawWidth
        creator_col_width = max(
            logo_width, creator_para.wrap(avg_col_width, doc.height)[0]
        )
        # from there determine the width of the location / snapshot images

        # we expect the images to have a ratio of 1.5 (width/height)
        img_width = (
            doc.width - creator_col_width - table_col_padding_total
        ) / 2.0 - table_col_padding_total
        img_height = img_width / 1.5

        street_map_img = None
        if (
            site
            and site.street_map_f
            and getattr(site.street_map_f, "file", None)
            and getattr(site.street_map_f, "size", None)
        ):
            street_map_img = _get_scaled_image_flowable_from_img_file(
                site.street_map_f, img_width, img_height
            )
            street_map_img.hAlign = "RIGHT"

        snapshot_img = None
        if (
            site
            and site.snapshot_f
            and getattr(site.snapshot_f, "file", None)
            and getattr(site.snapshot_f, "size", None)
        ):
            snapshot_img = _get_scaled_image_flowable_from_img_file(
                site.snapshot_f, img_width, img_height
            )
            snapshot_img.hAlign = "CENTER"

        location_img1 = street_map_img or snapshot_img
        location_img2 = snapshot_img if street_map_img else None

        row_title = [
            Paragraph(_("Traffic Evaluation"), styles["title"]),
            None,
            None,
        ]
        row_configuration_and_creator = [
            Paragraph(
                self._CONFIGURATION_PARA_FORMAT_STRING.format(
                    align="LEFT",
                    period=configuration.period_str,
                    time_frame=configuration.time_frame_str,
                    weekdays=", ".join(
                        str(WEEKDAY_STR_MAP[Weekdays.from_iso_weekday(weekday)])
                        for weekday in filter_iso_weekdays_in_period(
                            configuration.period,
                            [w.iso_weekday for w in configuration.weekdays],
                        )
                    ),
                    vehicle_classes=configuration.vehicle_classes_str,
                ),
                styles["configuration"],
            ),
            None,
            [logo_img or NullDraw(), creator_para],
        ]
        row_header_site = [
            Paragraph(
                self._HEADER_SITE_PARA_FORMAT_STRING.format(
                    header_title=_("Measuring Site"),
                    site_name=site.name if site else "",
                    site_name_font_size=styles["heading"].fontSize * 0.5,
                ),
                styles["heading"],
            ),
            None,
            None,
        ]
        row_location = [
            [location_img1 or NullDraw()],
            [location_img2 or NullDraw()],
            None,
        ]
        row_coordinates = [
            Paragraph(
                self._COORDINATES_PARA_FORMAT_STRING.format(
                    align="RIGHT" if location_img1 else "LEFT",
                    coordinates_text=str(_("Coordinates")),
                    coordinates=(
                        _("Unknown")
                        if not site or not site.coordinates
                        else f"{str(site.coordinates[1])}, {str(site.coordinates[0])}"
                    ),
                ),
                styles["creator"],
            ),
            None,
            None,
        ]

        t = Table(
            [
                row_title,
                row_configuration_and_creator,
                row_header_site,
                row_location,
                row_coordinates,
            ],
            style=self._HEADER_TABLE_STYLE,
        )

        header_frame_top_padding = header_frame_bottom_padding = (
            self._FRAME_DEFAULT_PADDING
        )
        header_table_height = t.wrap(doc.width, doc.height)[1]
        header_frame_height = (
            header_table_height + header_frame_top_padding + header_frame_bottom_padding
        )
        header_frame_y = doc.pagesize[1] - doc.topMargin - header_frame_height
        self._HEADER_FRAME_HEIGHT = header_frame_height

        return Frame(
            doc.leftMargin,
            header_frame_y,
            doc.width,
            header_frame_height,
            id="HEADER",
            showBoundary=_DEBUG,
        ), [t]

    def make_template_and_story(
        self,
        doc: BaseDocTemplate,
        creator: ReportCreator,
        site: ReportMeasuringSite,
        configuration: ReportConfiguration,
    ) -> typing.Tuple[PageTemplate, typing.List[Flowable]]:
        """generate ReportLab page template and story"""

        footer_frame, footer_story = self._get_footer_story_and_frame(doc)
        header_frame, header_story = self._get_header_story_and_frame(
            doc, creator, site, configuration
        )

        content_frame_y = footer_frame.height + footer_frame.y1
        content_frame_height = header_frame.y1 - content_frame_y
        content_frame = Frame(
            doc.leftMargin,
            content_frame_y,
            doc.width,
            content_frame_height,
            id="CONTENT",
            showBoundary=_DEBUG,
        )

        content_story = self._get_content_story(
            content_frame, creator=creator, site=site, configuration=configuration
        )

        return (
            PageTemplate(
                id=self.__class__.__name__,
                frames=[header_frame, content_frame, footer_frame],
                onPage=self._on_page,
            ),
            header_story
            + [FrameBreak()]
            + content_story
            + [FrameBreak()]
            + footer_story,
        )


class ReportPageWithoutHeader(ReportPage):
    pass


class MultiDrawingWithHeadingPage(ReportPage):
    """Report page that renders a heading with a drawing one below the other"""

    h_align = "CENTER"

    @abstractmethod
    def _get_drawing_contents(self, width: float, height: float) -> typing.List[Widget]:
        """returns drawing contents as list of Widget"""

    @abstractmethod
    def _get_heading_texts(self, style: ParagraphStyle) -> typing.List[str]:
        """returns the heading texts as list of str"""

    def _get_drawings_size(
        self, width: float, height: float, n_drawings: int
    ) -> typing.Tuple[float, float]:
        return width, (height - width) / float(n_drawings)

    def _get_content_story(self, frame: Frame, **kwargs) -> typing.List[Flowable]:
        frame_width, frame_height = _get_frame_size(frame)
        paragraphs = [
            Paragraph(t, styles["heading"])
            for t in self._get_heading_texts(styles["heading"])
        ]
        p_height = sum(
            [
                p.wrap(frame_width, frame_height)[1]
                + p.getSpaceAfter()
                + p.getSpaceBefore()
                for p in paragraphs
            ]
        )

        width, height = self._get_drawings_size(
            frame_width, frame_height - p_height, len(paragraphs)
        )
        story = []
        for i, widget in enumerate(self._get_drawing_contents(width, height)):
            story.append(paragraphs[i])
            widget_bounds = deepcopy(widget).getBounds()
            if not widget_bounds:
                continue
            w, h = (
                widget_bounds[2] - widget_bounds[0],
                widget_bounds[3] - widget_bounds[1],
            )
            d = Drawing(w, h)
            d.hAlign = self.h_align
            # d.vAlign = 'CENTER'
            d.add(widget)
            story.append(d)
        return story


class MultiDrawingWithoutHeadingPage(ReportPageWithoutHeader):
    """Report page without heading with a drawing one below the other"""

    @abstractmethod
    def _get_drawing_contents(self, width: float, height: float) -> typing.List[Widget]:
        """returns drawing contents as list of Widget"""

    @abstractmethod
    def _get_heading_texts(self, style: ParagraphStyle) -> typing.List[str]:
        """returns the heading texts as list of str"""

    def _get_drawings_size(
        self, width: float, height: float, n_drawings: int
    ) -> typing.Tuple[float, float]:
        return width, (height - width) / float(n_drawings)

    def _get_content_story(self, frame: Frame, **kwargs) -> typing.List[Flowable]:
        frame_width, frame_height = _get_frame_size(frame)
        paragraphs = [
            Paragraph(t, styles["heading"])
            for t in self._get_heading_texts(styles["heading"])
        ]
        p_height = sum(
            [
                p.wrap(frame_width, frame_height)[1]
                + p.getSpaceAfter()
                + p.getSpaceBefore()
                for p in paragraphs
            ]
        )

        width, height = self._get_drawings_size(
            frame_width, frame_height - p_height, len(paragraphs)
        )
        story = []
        for i, c in enumerate(self._get_drawing_contents(width, height)):
            d = Drawing(width, height)
            d.hAlign = "CENTER"
            d.add(c)
            story.append(paragraphs[i])
            story.append(d)
        return story


class DrawingWithHeadingPage(MultiDrawingWithHeadingPage):
    """Report page that renders a heading with a drawing"""

    quadratic_drawing = True

    @abstractmethod
    def _get_drawing_content(self, width: float, height: float) -> Widget:
        """returns drawing content as Widget"""

    @abstractmethod
    def _get_heading_text(self, style: ParagraphStyle) -> str:
        """returns the heading text as str"""

    def _get_drawing_contents(self, width: float, height: float) -> typing.List[Widget]:
        return [self._get_drawing_content(width, height)]

    def _get_heading_texts(self, style: ParagraphStyle) -> typing.List[str]:
        return [self._get_heading_text(style)]

    def _get_drawings_size(
        self, height: float, width: float, n_drawings: int
    ) -> typing.Tuple[float, float]:
        if self.quadratic_drawing:
            return (min(width, height),) * 2
        return height, width


class BaseIntersectionDiagramPage(DrawingWithHeadingPage):
    """Base ReportPage that draws different intersection diagrams"""

    def __init__(
        self,
        data: typing.Dict[CardinalPoint, typing.Dict[str, int]],
        direction_names: typing.Optional[typing.Dict[CardinalPoint, str]] = None,
        heading_text: str = _("Intersection Diagram"),  # noqa: B008
    ):
        self._data = data
        self._direction_names = direction_names
        self._heading_text = heading_text

    @property
    def data(self) -> typing.Dict[CardinalPoint, typing.Dict[str, int]]:
        return self._data

    @property
    def direction_names(self) -> typing.Optional[typing.Dict[CardinalPoint, str]]:
        return self._direction_names

    @abstractmethod
    def _get_drawing_content(self, width: float, height: float) -> Widget:
        """returns drawing content as Widget"""

    @abstractmethod
    def _get_heading_text(self, style: ParagraphStyle) -> str:
        """returns the heading text as str"""


class IntersectionDiagramPage(BaseIntersectionDiagramPage):
    """ReportPage that draws the IntersectionDiagram"""

    def __repr__(self) -> str:
        return "<{class_name}: {relations} Relations>".format(
            class_name=self.__class__.__name__,
            relations=sum(
                [v for orig, dest in self._data.items() for v in dest.values()]
            ),
        )

    def _get_drawing_content(self, width: float, height: float) -> Widget:
        return IntersectionDiagram(self._data, width, self._direction_names)

    def _get_heading_text(self, style: ParagraphStyle) -> str:
        return _(self._heading_text)


class SingleOriginIntersectionVehicleClassesDiagramPage(BaseIntersectionDiagramPage):
    """ReportPage that draws the SingleOriginIntersectionVehicleClassesDiagram"""

    def __init__(
        self,
        origin: CardinalPoint,
        data: typing.Dict[CardinalPoint, typing.Dict[str, int]],
        data_dest_totals: typing.Dict[CardinalPoint, int],
        direction_names: typing.Optional[typing.Dict[CardinalPoint, str]] = None,
        vehicle_classes_names: typing.Dict[VehicleClasses, str] = None,
        **extra_kwargs,
    ):
        super().__init__(data, direction_names, **extra_kwargs)
        self._origin = origin
        self._data_dest_totals = data_dest_totals
        self._vehicle_classes_names = vehicle_classes_names or {}

    @property
    def origin(self) -> CardinalPoint:
        return self._origin

    def __repr__(self) -> str:
        return "<{class_name}:\nOrigin {origin}\n{relations} Relations>".format(
            class_name=self.__class__.__name__,
            origin=self._origin,
            relations=sum(
                [
                    v
                    for dest, vehicle_class in self._data.items()
                    for v in vehicle_class.values()
                ]
            ),
        )

    def _get_drawing_content(self, width: float, height: float) -> Widget:
        return SingleOriginIntersectionVehicleClassesDiagram(
            self._origin,
            self._data,
            self._data_dest_totals,
            width,
            self._direction_names,
            self._vehicle_classes_names,
        )

    def _get_heading_text(self, style: ParagraphStyle) -> str:
        origin_name = self._direction_names.get(self._origin, self._origin.name)
        return """
            <para>
                {title}
                <FONT face="DejaVuSans" size={origin_name_font_size} color=darkgreen>
                    {origin_name}
                </FONT>
            </para>
            """.format(
            title=escape(self._heading_text),
            origin_name=escape(origin_name),
            origin_name_font_size=style.fontSize * 0.5,
        )


class VehicleClassesTimeDiagramData(object):
    """Simple class holding the data for a VehicleClassesTimeDiagramPage diagram"""

    def __init__(
        self,
        name: str,
        timestamps: typing.Sequence[datetime.datetime],
        series: typing.Sequence[typing.Sequence[int]],
        vehicle_classes: typing.Sequence[VehicleClasses],
        vehicle_classes_names: typing.Sequence[str],
        data_total: typing.Optional[int] = None,
    ):
        self._name = name
        self._timestamps = timestamps
        self._series = series
        self._vehicle_classes = vehicle_classes
        self._vehicle_classes_names = vehicle_classes_names
        self._data_total = data_total

    @property
    def name(self) -> str:
        return self._name

    @property
    def timestamps(self) -> typing.Sequence[datetime.datetime]:
        return self._timestamps

    @property
    def series(self) -> typing.Sequence[typing.Sequence[int]]:
        return self._series

    @property
    def vehicle_classes(self) -> typing.Sequence[VehicleClasses]:
        return self._vehicle_classes

    @property
    def vehicle_classes_names(self) -> typing.Sequence[str]:
        return self._vehicle_classes_names

    @property
    def data_total(self):
        return self._data_total

    def __eq__(self, other: "VehicleClassesTimeDiagramData") -> bool:
        if isinstance(other, self.__class__):
            return self.__dict__ == other.__dict__
        return False


class VehicleClassesTimeDiagramPage(MultiDrawingWithHeadingPage):
    """ReportPage that draws the vehicle classes as stacked bars over time"""

    def __init__(
        self,
        *data: VehicleClassesTimeDiagramData,
        data_series_groups: typing.Optional[
            typing.Sequence[typing.Sequence[int]]
        ] = None,
        y_axis_max_value: typing.Optional[int] = None,
        title_prefix: str = None,
    ):
        self._data = data
        self._data_series_groups = data_series_groups
        self._y_axis_max_value = y_axis_max_value
        self._title_prefix = title_prefix

    @property
    def data(self) -> typing.Tuple[VehicleClassesTimeDiagramData]:
        return self._data

    def __repr__(self) -> str:
        return "<{class_name}:{first_delimiter}{names}>".format(
            class_name=self.__class__.__name__,
            first_delimiter="" if len(self._data) == 1 else "\n",
            names="\n".join([d.name for d in self._data]),
        )

    def _get_drawings_size(
        self, width: float, height: float, n_drawings: int
    ) -> typing.Tuple[float, float]:
        return width, height / float(max(n_drawings, 3))

    def _get_drawing_contents(self, width: float, height: float) -> typing.List[Widget]:
        drawing_contents = []

        for d in self._data:
            if d.vehicle_classes:
                diagram = TimeStackedBarDiagram(
                    d.timestamps,
                    d.series,
                    d.vehicle_classes_names,
                    [VEHICLE_CLASSES_COLORS[vc] for vc in d.vehicle_classes],
                    width,
                    height,
                    series_groups=self._data_series_groups,
                    data_total=d.data_total,
                    max_value=self._y_axis_max_value,
                    date_format=date_format,
                )
                drawing_contents.append(diagram)

        return drawing_contents

    def _get_heading_texts(self, style: ParagraphStyle) -> typing.List[str]:
        title = "{}" + _("Time Diagram")
        return [
            """
        <para>
            {title}
            <FONT face="DejaVuSans" size={name_font_size} color=darkgreen>{name}</FONT>
        </para>""".format(
                title=escape(
                    title.format(f"{self._title_prefix} " if self._title_prefix else "")
                ),
                name=escape(d.name),
                name_font_size=style.fontSize * 0.5,
            )
            for d in self._data
        ]


class VehicleClassesPieDiagramPage(MultiDrawingWithHeadingPage):
    """ReportPage that draws the vehicle classes as pie"""

    h_align = "LEFT"

    def __init__(
        self,
        *data: VehicleClassesTimeDiagramData,
        data_series_groups: typing.Optional[
            typing.Sequence[typing.Sequence[int]]
        ] = None,
        data_total: typing.Optional[int] = None,
    ):
        self._data = data
        self._data_series_groups = data_series_groups
        self._data_total = data_total

    @property
    def data(self) -> typing.Tuple[VehicleClassesTimeDiagramData]:
        return self._data

    def __repr__(self) -> str:
        return "<{class_name}:{first_delimiter}{names}>".format(
            class_name=self.__class__.__name__,
            first_delimiter="" if len(self._data) == 1 else "\n",
            names="\n".join([d.name for d in self._data]),
        )

    def _get_drawings_size(
        self, width: float, height: float, n_drawings: int
    ) -> typing.Tuple[float, float]:
        return width, height / float(max(n_drawings, 3))

    def _get_drawing_contents(self, width: float, height: float) -> typing.List[Widget]:
        return [
            VehicleClassPieDiagram(
                d.timestamps,
                d.series,
                d.vehicle_classes_names,
                [VEHICLE_CLASSES_COLORS[vc] for vc in d.vehicle_classes],
                width,
                height,
                series_groups=self._data_series_groups,
                data_total=d.data_total,
                date_format=date_format,
            )
            for d in self._data
        ]

    def _get_heading_texts(self, style: ParagraphStyle) -> typing.List[str]:
        return [
            """
        <para>
            {title}
            <FONT face="DejaVuSans" size={name_font_size} color=darkgreen>{name}</FONT>
        </para>""".format(
                title=_("Pie Chart"),
                name=escape(d.name),
                name_font_size=style.fontSize * 0.5,
            )
            for d in self._data
        ]


class VehicleClassesTablePage(MultiDrawingWithoutHeadingPage):
    """ReportPage that draws the vehicle classes as table"""

    first_col_width = 40
    first_row_height = 120
    col_shift = 0
    first_col_shift = 1
    first_row_shift = 5
    heading_title = _("Lane table")
    table_class = VehicleClassTable

    def __init__(
        self, *data: VehicleClassesTimeDiagramData, extended_timestamps: str = ""
    ):
        self._data = data
        self._extended_timestamps = extended_timestamps

    @property
    def data(self) -> typing.Tuple[VehicleClassesTimeDiagramData]:
        return self._data

    def __repr__(self) -> str:
        return "<{class_name}:{first_delimiter}{names}>".format(
            class_name=self.__class__.__name__,
            first_delimiter="" if len(self._data) == 1 else "\n",
            names="\n".join([d.name for d in self._data]),
        )

    def _get_drawings_size(
        self, width: float, height: float, n_drawings: int
    ) -> typing.Tuple[float, float]:
        return width, height

    def _get_drawing_contents(self, width: float, height: float) -> typing.List[Widget]:
        return [
            self.table_class(
                d.timestamps,
                d.series,
                d.vehicle_classes_names,
                width,
                height,
                header_frame_height=self._HEADER_FRAME_HEIGHT,
                footer_frame_height=self._FOOTER_FRAME_HEIGHT,
                first_col_width=self.first_col_width,
                first_row_height=self.first_row_height,
                col_shift=self.col_shift,
                first_col_shift=self.first_col_shift,
                first_row_shift=self.first_row_shift,
                extended_timestamps=self._extended_timestamps,
            )
            for d in self._data
        ]

    def _get_heading_texts(self, style: ParagraphStyle) -> typing.List[str]:
        return [
            """
        <para>
            {title}
            <FONT face="DejaVuSans" size={name_font_size} color=darkgreen>{name}</FONT>
        </para>""".format(
                title=escape(self.heading_title),
                name=escape(d.name),
                name_font_size=style.fontSize * 0.5,
            )
            for d in self._data
        ]


class VehicleCountByClassTablePage(ReportPage):
    def __init__(
        self,
        vehicle_classes_names,
        vehicle_classes_counts,
    ):
        self.vehicle_classes_names = vehicle_classes_names
        self.vehicle_classes_counts = vehicle_classes_counts

    def __repr__(self) -> str:
        return "<{class_name}:{names}>".format(
            class_name=self.__class__.__name__,
            names="\n".join([name for name in self.vehicle_classes_names]),
        )

    def _get_content_story(self, frame: Frame, **kwargs) -> typing.List[Flowable]:
        _HEADING_TEXT = """
        <para>
            {title}
        </para>""".format(
            title=_("Vehicle Count by Class")
        )

        data = [(_("Vehicle Class"), _("Total Count"), _("Percentage"))]
        grand_total = sum(self.vehicle_classes_counts)
        vehicle_classes_shares = [
            "{:.2f}%".format((count / grand_total) * 100) if grand_total else "–"
            for count in self.vehicle_classes_counts
        ]

        data.extend(
            zip(
                self.vehicle_classes_names,
                self.vehicle_classes_counts,
                vehicle_classes_shares,
            )
        )

        col_widths = [frame.width * 0.4, frame.width * 0.3, frame.width * 0.3]

        table = Table(data, colWidths=col_widths)
        style = TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, (0, 0, 0)),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("BACKGROUND", (0, 0), (-1, 0), colors.gray),
            ]
        )
        table.setStyle(style)

        return [
            Spacer(1, 0),
            Paragraph(_HEADING_TEXT, styles["heading"]),
            table,
        ]


class PedestrianPolygonSnapshotPage(ReportPage):
    _TITLE = _("Pedestrian Polygons")
    _HEADING_TEXT_TEMPLATE = "<para>{title}</para>"
    _LINE_COLOR = (0x00, 0x86, 0x31)
    _TEXT_COLOR = (0x10, 0x00, 0xC3)
    _TEXT_FONT = cv2.FONT_HERSHEY_SIMPLEX

    def __init__(self, port_lines_data=None):
        super().__init__()
        self.port_lines_data = port_lines_data or []

    @property
    def heading_text(self):
        return self._HEADING_TEXT_TEMPLATE.format(title=self._TITLE)

    def _calculate_coordinates(self, line, width, height):
        x1 = int(line["x1"] * width)
        y1 = int(line["y1"] * height)
        x2 = int(line["x2"] * width)
        y2 = int(line["y2"] * height)
        return (x1, y1), (x2, y2)

    def _annotate_snapshot_with_polygons(
        self, snapshot_img: typing.BinaryIO, polygons: typing.Mapping
    ) -> BytesIO:
        np_arr = np.frombuffer(snapshot_img.read(), np.uint8)
        cv_image = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)

        for port in polygons:
            if not port.get("port_lines"):
                continue

            centroid_x, centroid_y = 0, 0
            valid_lines_count = 0

            for line in port["port_lines"]:
                if line.get("disabled"):
                    continue

                (x1, y1), (x2, y2) = self._calculate_coordinates(
                    line, cv_image.shape[1], cv_image.shape[0]
                )

                centroid_x += x1 + x2
                centroid_y += y1 + y2
                valid_lines_count += 1

                cv2.line(cv_image, (x1, y1), (x2, y2), self._LINE_COLOR, 5)

            if valid_lines_count > 0:
                centroid = (
                    centroid_x // (2 * valid_lines_count),
                    centroid_y // (2 * valid_lines_count),
                )

                text = port["name"]
                font_scale = 1
                thickness = 2
                text_size, _ = cv2.getTextSize(
                    text, self._TEXT_FONT, font_scale, thickness
                )
                text_width, text_height = text_size

                # Adjust text position if it's near the image boundaries
                if centroid[0] + text_width > cv_image.shape[1]:
                    centroid = (cv_image.shape[1] - text_width, centroid[1])
                if centroid[1] - text_height < 0:
                    centroid = (centroid[0], text_height)

                cv2.putText(
                    cv_image,
                    text,
                    centroid,
                    self._TEXT_FONT,
                    font_scale,
                    self._TEXT_COLOR,
                    thickness,
                )

        _, buffer = cv2.imencode(".png", cv_image)
        return BytesIO(buffer.tobytes())

    def _get_polygons_from_port_lines_data(self, width, height):
        polygons = []
        for port in self.port_lines_data:
            polygon = []
            for line in port["port_lines"]:
                (x1, y1), (x2, y2) = self._calculate_coordinates(line, width, height)
                polygon.extend([(x1, y1), (x2, y2)])
            polygons.append(polygon)
        return polygons

    def _get_content_story(self, frame: Frame, **kwargs) -> typing.List[Flowable]:
        site: ReportMeasuringSite = kwargs.get("site")
        snapshot_img = (
            getattr(site.snapshot_f, "file", None)
            if site and getattr(site.snapshot_f, "size", None)
            else None
        )

        if not self.port_lines_data or not snapshot_img:
            # TODO: handle snapshot_img missing (display error image)
            return [
                Spacer(1, 0.5 * inch),
                Paragraph(self.heading_text, styles["heading"]),
            ]

        snapshot_f_pos = site.snapshot_f.tell()
        snapshot_f_w_polygons = self._annotate_snapshot_with_polygons(
            snapshot_img, self.port_lines_data
        )
        site.snapshot_f.seek(snapshot_f_pos)

        img = _get_scaled_image_flowable_from_img_file(
            snapshot_f_w_polygons,
            width=frame.width,
            height=frame.width,
            preserve_ratio=True,
        )

        return [
            Spacer(1, 0),
            Paragraph(self.heading_text, styles["heading"]),
            img,
        ]


class ExtendedDailyTablePage(VehicleClassesTablePage):
    first_col_width = 60
    heading_title = _("Extended daily")
    table_class = ExtendedVehicleClassTable


class ExtendedVehicleClassesTablePage(VehicleClassesTablePage):
    first_col_width = 60
    heading_title = _("Extended table")
    table_class = ExtendedVehicleClassTable


class ExtendedVehicleClassesDailyTablePage(VehicleClassesTablePage):
    first_col_width = 55
    heading_title = _("Lane daily")
    table_class = ExtendedVehicleClassTable


class SpeedFiguresDiagramData(object):
    """Simple class holding the data for a SpeedFiguresDiagramPage diagram"""

    def __init__(
        self,
        name: str,
        directions: typing.Sequence[str],
        data: typing.Sequence[typing.Sequence[int]],
        speed_figures: typing.Sequence[str],
    ):
        self._name = name
        self._directions = directions
        self._data = data
        self._speed_figures = speed_figures

    @property
    def name(self) -> str:
        return self._name

    @property
    def directions(self) -> typing.Sequence[str]:
        return self._directions

    @property
    def data(self) -> typing.Sequence[typing.Sequence[int]]:
        return self._data

    @property
    def speed_figures(self) -> typing.Sequence[str]:
        return self._speed_figures

    def __eq__(self, other: "SpeedFiguresDiagramData") -> bool:
        if isinstance(other, self.__class__):
            return self.__dict__ == other.__dict__
        return False


class SpeedFigureTablePage(MultiDrawingWithoutHeadingPage):
    """ReportPage that draws the speed figures as table"""

    def __init__(self, *data: SpeedFiguresDiagramData, speed_metric: str = "km/h"):
        self._data = data
        self.speed_metric = speed_metric

    @property
    def data(self) -> typing.Tuple[SpeedFiguresDiagramData]:
        return self._data

    def __repr__(self) -> str:
        return "<{class_name}:{first_delimiter}{names}>".format(
            class_name=self.__class__.__name__,
            first_delimiter="" if len(self._data) == 1 else "\n",
            names="\n".join([d.name for d in self._data]),
        )

    def _get_drawings_size(
        self, width: float, height: float, n_drawings: int
    ) -> typing.Tuple[float, float]:
        return width, height

    def _get_drawing_contents(self, width: float, height: float) -> typing.List[Widget]:
        return [
            SpeedFigureTable(
                d.directions,
                d.data,
                d.speed_figures,
                header_frame_height=self._HEADER_FRAME_HEIGHT,
                footer_frame_height=self._FOOTER_FRAME_HEIGHT,
                width=width,
                height=200,
                x=0,
                y=290,
                first_col_width=50,
                first_row_height=10,
                first_col_shift=30,
                col_shift=30,
                capitalize_header=True,
                speed_metric=self.speed_metric,
            )
            for d in self._data
        ]

    def _get_heading_texts(self, style: ParagraphStyle) -> typing.List[str]:
        return [
            """
        <para>
            {title}
            <FONT face="DejaVuSans" size={name_font_size} color=darkgreen>{name}</FONT>
        </para>""".format(
                title=_("Speed figures"),
                name=escape(d.name),
                name_font_size=style.fontSize * 0.5,
            )
            for d in self._data
        ]


class TimeLineChartData(object):
    """Simple class holding the data for a TimeLineChartPage diagram"""

    def __init__(
        self,
        name: str,
        timestamps: typing.Sequence[datetime.datetime],
        series: typing.Sequence[typing.Sequence[int]],
        directions: typing.Sequence[str],
    ):
        self._name = name
        self._timestamps = timestamps
        self._series = series
        self._directions = directions

    @property
    def name(self) -> str:
        return self._name

    @property
    def timestamps(self) -> typing.Sequence[datetime.datetime]:
        return self._timestamps

    @property
    def series(self) -> typing.Sequence[typing.Sequence[int]]:
        return self._series

    @property
    def directions(self) -> typing.Sequence[str]:
        return self._directions

    def __eq__(self, other: "TimeLineChartData") -> bool:
        if isinstance(other, self.__class__):
            return self.__dict__ == other.__dict__
        return False


class TimeLineChartPage(DrawingWithHeadingPage):
    """ReportPage that draws time lines for each direction"""

    labels_count = 30
    h_align = "LEFT"

    def __init__(self, data: TimeLineChartData):
        self._data = data

    @property
    def data(self) -> TimeLineChartData:
        return self._data

    def __repr__(self) -> str:
        return "<{class_name}:{name}>".format(
            class_name=self.__class__.__name__,
            name=self._data.name,
        )

    def _get_drawing_content(self, width: float, height: float) -> Widget:
        return TimeLineChartDiagram(
            self._data.timestamps,
            self._data.series,
            self._data.directions,
            width=width,
            height=height,
            labels_count=self.labels_count,
        )

    def _get_heading_text(self, style: ParagraphStyle) -> str:
        return """
        <para>
            {title}
            <FONT face="DejaVuSans" size={name_font_size} color=darkgreen>{name}</FONT>
        </para>""".format(
            title=_("Traffic volume flow line"),
            name=escape(self._data.name),
            name_font_size=style.fontSize * 0.5,
        )


class SpeedBinsDiagramPage(DrawingWithHeadingPage):
    """ReportPage that draws the speed bins as stacked bars"""

    h_align = "LEFT"

    def __init__(self, data: SpeedFiguresDiagramData):
        self._data = data

    @property
    def data(self) -> SpeedFiguresDiagramData:
        return self._data

    def __repr__(self) -> str:
        return "<{class_name}:{name}>".format(
            class_name=self.__class__.__name__,
            name=self._data.name,
        )

    def _get_drawing_content(self, width: float, height: float) -> Widget:
        return SpeedBinStackedBarDiagram(
            self._data.speed_figures,
            self._data.data,
            self._data.directions,
            width=width,
            height=height,
        )

    def _get_heading_text(self, style: ParagraphStyle) -> str:
        return """
        <para>
            {title}
        </para>""".format(
            title=_("Speed bins"),
        )


def create_pdf_report(
    file_io: typing.BinaryIO,
    pages: typing.Sequence[ReportPage],
    creator: ReportCreator,
    site: ReportMeasuringSite,
    configuration: ReportConfiguration,
) -> None:
    _DOC_LEFT_MARGIN = cm * 1
    _DOC_RIGHT_MARGIN = cm * 1
    _DOC_TOP_MARGIN = cm * 0.5
    _DOC_BOTTOM_MARGIN = cm * 0.5

    doc = BaseDocTemplate(
        file_io,
        leftMargin=_DOC_LEFT_MARGIN,
        rightMargin=_DOC_RIGHT_MARGIN,
        topMargin=_DOC_TOP_MARGIN,
        bottomMargin=_DOC_BOTTOM_MARGIN,
        # title='{} {}'.format(_('Traffic Evaluation'), _('powered by DataCollect')),
        # author=author
    )
    story = []
    page_templates = []

    for page in pages:
        page_template, page_story = page.make_template_and_story(
            doc, creator, site, configuration
        )
        if story:
            story.extend([NextPageTemplate(page_template.id), PageBreak()])
        story.extend(page_story)
        page_templates.append(page_template)

    doc.addPageTemplates(page_templates)
    doc.build(story)


if __name__ == "__main__":
    from django.conf import settings
    from django.core.wsgi import get_wsgi_application

    from measuring.reporting.core.tests.data.pdf import (
        TEST_DATA_INTERSECTION,
        TEST_DATA_INTERSECTION_NAMES,
        TEST_DATA_INTERSECTION_SINGLE_ORIGIN_SOUTH,
        TEST_DATA_SERIES,
        TEST_DATA_TIMESTAMPS,
        TEST_DATA_VEHICLE_CLASSES,
    )

    # replace Django imports
    if not settings.configured:
        settings.configure()
    get_wsgi_application()

    with open(sys.argv[4], "rb") as f_street_map:
        with open(sys.argv[3], "rb") as f_snapshot:
            with open(sys.argv[2], "rb") as f_logo:
                with open(sys.argv[1], "wb") as f:
                    create_pdf_report(
                        f,
                        [
                            IntersectionDiagramPage(
                                TEST_DATA_INTERSECTION, TEST_DATA_INTERSECTION_NAMES
                            ),
                            SingleOriginIntersectionVehicleClassesDiagramPage(
                                CardinalPoint.SOUTH,
                                TEST_DATA_INTERSECTION_SINGLE_ORIGIN_SOUTH,
                                TEST_DATA_INTERSECTION_NAMES,
                            ),
                            VehicleClassesTimeDiagramPage(
                                VehicleClassesTimeDiagramData(
                                    "Igelstraße",
                                    TEST_DATA_TIMESTAMPS,
                                    TEST_DATA_SERIES,
                                    TEST_DATA_VEHICLE_CLASSES,
                                ),
                                VehicleClassesTimeDiagramData(
                                    "Fuchsstraße",
                                    TEST_DATA_TIMESTAMPS,
                                    TEST_DATA_SERIES,
                                    TEST_DATA_VEHICLE_CLASSES,
                                ),
                                VehicleClassesTimeDiagramData(
                                    "Entenstraße",
                                    TEST_DATA_TIMESTAMPS,
                                    TEST_DATA_SERIES,
                                    TEST_DATA_VEHICLE_CLASSES,
                                ),
                            ),
                        ],
                        ReportCreator(
                            name="Verkehrsplanung",
                            email="buettgenbach@stadt-koeln.com",
                            city="Köln",
                            postal_code="50679",
                            country_code="DE",
                            street="Willy-Brandt-Platz 2 ",
                            phone="+49(0) 221/221-27177",
                            logo_f=f_logo,
                        ),
                        ReportMeasuringSite(
                            name="Zentraler Gürtel",
                            coordinates=(6.958307, 50.941357),
                            snapshot_f=f_snapshot,
                            # street_map_f=f_street_map
                        ),
                        ReportConfiguration(
                            timezone=pytz.UTC,
                            period=(
                                datetime.datetime.combine(
                                    datetime.date.today() - datetime.timedelta(days=3),
                                    datetime.time.min,
                                ).replace(tzinfo=pytz.utc),
                                datetime.datetime.combine(
                                    datetime.date.today(), datetime.time.max
                                ).replace(tzinfo=pytz.utc),
                            ),
                            time_frame=(
                                datetime.time.min,
                                datetime.time.max,
                            ),
                            weekdays=frozenset(Weekdays),
                            vehicle_classes=frozenset(
                                (
                                    VehicleClasses.CAR,
                                    VehicleClasses.TRUCK,
                                    VehicleClasses.MOTORBIKE,
                                    VehicleClasses.TRANSPORTER_W_WINDOW,
                                    VehicleClasses.BUS,
                                    VehicleClasses.TRUCK_W_TRAILER,
                                    VehicleClasses.CAR_W_TRAILER,
                                    VehicleClasses.BICYCLE,
                                    VehicleClasses.TRANSPORTER_WO_WINDOW,
                                    VehicleClasses.SEMI_TRAILER_TRUCK,
                                )
                            ),
                        ),
                    )
