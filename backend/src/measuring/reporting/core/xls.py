# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import contextlib
import datetime
import sys
import typing
from abc import ABC, abstractmethod
from io import BytesIO
from tempfile import NamedTemporaryFile

import pytz
from django.utils.formats import date_format
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from openpyxl import Workbook, styles
from openpyxl.cell import WriteOnlyCell
from openpyxl.drawing.image import Image as OpenpyxlImage
from openpyxl.styles import Border, Font, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet
from PIL import Image as PilImage

from measuring.reporting.core.base import (
    ReportConfiguration,
    ReportCreator,
    ReportMeasuringSite,
)
from measuring.reporting.core.tests.data.xls import (
    TEST_DATA_ODM_TIME_SERIES_CAR,
    TEST_DATA_ODM_TIME_SERIES_TOTAL,
    TEST_DATA_RAW,
)
from measuring.reporting.core.types import VehicleClasses, Weekdays
from measuring.reporting.core.xls_util import CardinalPoint, LabelBy, OrderBy, Turn
from utils.locale import locale_date_format

__all__ = [
    "create_xls_report",
    "ReportWorksheet",
    "OdmTimeSeriesWorksheet",
    "RawDataWorksheet",
    "RawDataSpeedWorksheet",
]


VERBOSE_NAME_FOR_TURN = {
    Turn.STRAIGHT_AHEAD: _("Straight"),
    Turn.RIGHT: _("Right"),
    Turn.LEFT: _("Left"),
    Turn.HALF_RIGHT: _("Half right"),
    Turn.SHARP_RIGHT: _("Sharp right"),
    Turn.HALF_LEFT: _("Half left"),
    Turn.SHARP_LEFT: _("Sharp left"),
    Turn.U_TURN: _("U-Turn"),
}

SHORT_VERBOSE_NAME_FOR_CARDINAL_POINT = {
    CardinalPoint.NORTH: _("N"),
    CardinalPoint.SOUTH: _("S"),
    CardinalPoint.WEST: _("W"),
    CardinalPoint.EAST: _("E"),
    CardinalPoint.SOUTH_EAST: _("SE"),
    CardinalPoint.NORTH_EAST: _("NE"),
    CardinalPoint.SOUTH_WEST: _("SW"),
    CardinalPoint.NORTH_WEST: _("NW"),
}

VERBOSE_NAME_FOR_CARDINAL_POINT = {
    CardinalPoint.NORTH: _("North"),
    CardinalPoint.SOUTH: _("South"),
    CardinalPoint.WEST: _("West"),
    CardinalPoint.EAST: _("East"),
    CardinalPoint.SOUTH_EAST: _("South East"),
    CardinalPoint.NORTH_EAST: _("North East"),
    CardinalPoint.SOUTH_WEST: _("South West"),
    CardinalPoint.NORTH_WEST: _("North West"),
}

# noinspection PyTypeChecker
DEFAULT_CARDINAL_POINT_NAMES = dict(
    (
        p,
        VERBOSE_NAME_FOR_CARDINAL_POINT[p],
    )
    for p in CardinalPoint
)


def _get_scaled_pil_image_from_img_file(
    img_f: typing.BinaryIO, width: float, height: float
):
    """
    Resizes image according to the provided width and height ratio
    """
    img = PilImage.open(img_f)
    img.thumbnail((int(width), int(height)))
    # Workaround for https://foss.heptapod.net/openpyxl/openpyxl/-/issues/1477
    buf = BytesIO()
    img.save(buf, format="png")
    return PilImage.open(buf)


class ReportWorksheet(ABC):
    """
    ABC that wraps `openpyxl.Worksheet`
    """

    def __init__(self):
        super().__init__()
        self._ws: typing.Optional[Worksheet] = None

    def __eq__(self, other: ReportWorksheet) -> bool:
        if isinstance(other, self.__class__):
            return self.__dict__ == other.__dict__
        return False

    @abstractmethod
    def _write_worksheet(self) -> None:
        pass

    @abstractmethod
    def _get_title(self):
        pass

    def _get_formatted_value(self, value, **kwargs):
        value = WriteOnlyCell(self._ws, value=value)
        for style_attr, style_value in kwargs.items():
            setattr(value, style_attr, style_value)
        return value

    def _write_worksheet_data(self, data: typing.Sequence[typing.Tuple]) -> None:
        for row in data:
            self._ws.append(row)

    def generate(self, wb: Workbook) -> None:
        self._ws = wb.create_sheet(title=self._get_title())
        self._write_worksheet()


class SummaryWorksheet(ReportWorksheet):
    """
    Summary worksheet showing general report information
    """

    def __init__(
        self,
        creator: ReportCreator,
        site: ReportMeasuringSite,
        configuration: ReportConfiguration,
    ) -> None:
        super().__init__()
        self._creator = creator
        self._site = site
        self._configuration = configuration

    def _write_worksheet(self) -> None:
        self._ws.column_dimensions["A"].width = 25.0
        self._ws.column_dimensions["B"].width = 50.0

        if (
            self._creator.logo_f
            and getattr(self._creator.logo_f, "file", None)
            and getattr(self._creator.logo_f, "size", None)
        ):
            img = _get_scaled_pil_image_from_img_file(self._creator.logo_f, 200, 200)
            openpyxl_img = OpenpyxlImage(img)
            openpyxl_img.anchor = "B1"
            self._ws.add_image(openpyxl_img)
            # Fill sheet with empty lines to the height of the image
            for __ in enumerate(
                range(0, int(img.height), int(self._ws.sheet_format.defaultRowHeight))
            ):
                self._ws.append(["", ""])

        self._write_worksheet_data(
            (
                (
                    self._get_formatted_value(
                        gettext("Author"), font=styles.Font(bold=True)
                    ),
                    None,
                ),
                (
                    gettext("Name"),
                    self._creator.name,
                ),
                (
                    gettext("eMail"),
                    self._creator.email,
                ),
                (
                    gettext("Phone"),
                    self._creator.phone,
                ),
                (
                    gettext("Address"),
                    self._creator.address_str.replace("\n", " — "),
                ),
                (
                    None,
                    None,
                ),
                (
                    self._get_formatted_value(
                        gettext("Location"), font=styles.Font(bold=True)
                    ),
                    None,
                ),
                (
                    gettext("Site"),
                    self._site.name,
                ),
                (
                    gettext("Coordinates"),
                    self._site.coordinates_str,
                ),
                (
                    None,
                    None,
                ),
                (
                    self._get_formatted_value(
                        gettext("Configuration"), font=styles.Font(bold=True)
                    ),
                    None,
                ),
                (
                    gettext("Period"),
                    self._configuration.period_str,
                ),
                (
                    gettext("Time frame"),
                    self._configuration.time_frame_str,
                ),
                (
                    gettext("Time Interval"),
                    self._configuration.time_interval_str,
                ),
                (
                    gettext("Weekdays"),
                    self._configuration.weekdays_str,
                ),
                (
                    gettext("Vehicle classes"),
                    self._configuration.vehicle_classes_str,
                ),
                (
                    gettext("Day times"),
                    self._configuration.day_times_str,
                ),
            )
        )

    def _get_title(self):
        return gettext("Summary")


class RawDataWorksheet(ReportWorksheet):
    """
    Worksheet showing the raw data
    (amount aggregated by [time, origin, destination, vehicle class]).
    """

    def __init__(
        self,
        default_direction_names: typing.Dict[CardinalPoint, str],
        time_range: typing.Sequence[datetime],
        vehicle_classes: typing.Sequence[VehicleClasses],
        vehicle_classes_names: typing.Dict[VehicleClasses, str],
        data: typing.Dict[typing.Tuple[datetime, str, str, str], int],
        direction_names_by_vehicle_class: typing.Optional[
            typing.Dict[VehicleClasses, typing.Dict[str, str]]
        ] = None,
    ) -> None:
        super().__init__()
        self._default_direction_names = default_direction_names
        self._direction_names_by_vehicle_class = {
            vc: (direction_names_by_vehicle_class or {}).get(
                vc, default_direction_names
            )
            for vc in vehicle_classes
        }
        self._directions_by_vehicle_class = {
            vc: self._direction_names_by_vehicle_class[vc].keys()
            for vc in vehicle_classes
        }
        self._time_range = list(time_range)
        self._vehicle_classes = vehicle_classes
        self._vehicle_classes_names = vehicle_classes_names
        self._data = data

    @property
    def default_direction_names(self):
        return self._default_direction_names

    @property
    def time_range(self) -> typing.List[datetime]:
        return self._time_range

    @property
    def vehicle_classes(self) -> typing.Sequence[VehicleClasses]:
        return self._vehicle_classes

    @property
    def data(self) -> typing.Dict[typing.Tuple[datetime, str, str, str], int]:
        return self._data

    def _write_title_row(self):
        self._ws.append(
            (
                gettext("Time"),
                gettext("Origin"),
                gettext("Origin direction"),
                gettext("Destination"),
                gettext("Destination direction"),
                gettext("Turn"),
                gettext("Class"),
                gettext("Volume"),
            )
        )

    def _write_row(
        self,
        dt: datetime,
        origin: CardinalPoint,
        dest: CardinalPoint,
        vehicle_class: VehicleClasses,
    ):
        val = self._data.get(
            (
                dt,
                origin,
                dest,
                vehicle_class,
            ),
            0,
        )
        self._ws.append(
            (
                locale_date_format(dt),
                self._direction_names_by_vehicle_class[vehicle_class][origin],
                str(VERBOSE_NAME_FOR_CARDINAL_POINT[origin]),
                self._direction_names_by_vehicle_class[vehicle_class][dest],
                str(VERBOSE_NAME_FOR_CARDINAL_POINT[dest]),
                str(VERBOSE_NAME_FOR_TURN[origin.get_turn_for_exit_point(dest)]),
                self._vehicle_classes_names.get(vehicle_class, str(vehicle_class)),
                val,
            )
        )

    def _write_worksheet(self) -> None:
        self._write_title_row()
        for dt in self._time_range:
            for vehicle_class in self._vehicle_classes:
                for origin in self._directions_by_vehicle_class[vehicle_class]:
                    for dest in self._directions_by_vehicle_class[vehicle_class]:

                        self._write_row(
                            dt,
                            CardinalPoint(origin),
                            CardinalPoint(dest),
                            VehicleClasses(vehicle_class),
                        )

        self._ws.freeze_panes = "A2"
        self._ws.auto_filter.ref = "A1:H1"
        self._ws.column_dimensions["A"].width = 25.0
        self._ws.column_dimensions["B"].width = 25.0
        self._ws.column_dimensions["C"].width = 20.0
        self._ws.column_dimensions["D"].width = 25.0
        self._ws.column_dimensions["E"].width = 20.0
        self._ws.column_dimensions["F"].width = 20.0
        self._ws.column_dimensions["G"].width = 25.0
        self._ws.column_dimensions["H"].width = 15.0

    def _get_title(self):
        return gettext("Raw data")


class RawDataSpeedWorksheet(ReportWorksheet):
    """
    Worksheet showing the raw data for a speed measurement
    (amount aggregated by [time, origin, destination, vehicle class]).
    """

    def __init__(
        self,
        data: typing.Sequence[typing.Dict[str, typing.Any]],
        speed_metric: str = "km/h",
        vehicle_classes_names=typing.Dict[VehicleClasses, str],
    ) -> None:
        super().__init__()
        self._data = data
        self.speed_metric = speed_metric
        self.vehicle_classes_names = vehicle_classes_names

    @property
    def data(self) -> typing.Sequence[typing.Dict[str, typing.Any]]:
        return self._data

    def _write_title_row(self):
        self._ws.append(
            (
                gettext("Time"),
                gettext("Class"),
                gettext(f"Speed ({self.speed_metric})"),
                gettext("Direction"),
            )
        )

    def _write_row(
        self,
        dt: datetime,
        origin: CardinalPoint,
        dest: CardinalPoint,
        vehicle_class: VehicleClasses,
        speed: int,
    ):
        self._ws.append(
            (
                date_format(dt, "DATETIME_FORMAT"),
                self.vehicle_classes_names[vehicle_class],
                speed,
                "{} → {}".format(
                    str(VERBOSE_NAME_FOR_CARDINAL_POINT[origin]),
                    str(VERBOSE_NAME_FOR_CARDINAL_POINT[dest]),
                ),
            )
        )

    def _write_worksheet(self) -> None:
        self._write_title_row()
        for item in self.data:
            self._write_row(
                item["timestamp"],
                item["origin"],
                item["destination"],
                item["vehicle_class"],
                item["speed"],
            )

        self._ws.freeze_panes = "A2"
        self._ws.auto_filter.ref = "A1:D1"
        self._ws.column_dimensions["A"].width = 25.0
        self._ws.column_dimensions["B"].width = 25.0
        self._ws.column_dimensions["C"].width = 25.0
        self._ws.column_dimensions["D"].width = 25.0

    def _get_title(self):
        return gettext("Raw data")


class OdmTimeSeriesWorksheet(ReportWorksheet):
    """
    Worksheet showing origin destination time series for one vehicle class
    """

    def __init__(
        self,
        title: str,
        direction_names: typing.Dict[CardinalPoint, str],
        time_series_odm_records: typing.Sequence[
            typing.Tuple[datetime.datetime, typing.Dict[typing.Tuple[str, str], int]]
        ],
        grand_total: typing.Optional[typing.Dict[typing.Tuple[str, str], int]] = None,
        vehicle_classes_total: typing.Optional[
            typing.Dict[str, typing.Dict[typing.Tuple[str, str], int]]
        ] = None,
        vehicle_classes_percentage: typing.Optional[
            typing.Dict[str, typing.Dict[typing.Tuple[str, str], float]]
        ] = None,
        turn_movements_percentage: typing.Optional[
            typing.Dict[typing.Tuple[str, str], int]
        ] = None,
        total_percentage: typing.Optional[
            typing.Dict[typing.Tuple[str, str], int]
        ] = None,
        phf: typing.Optional[typing.Dict[typing.Tuple[str, str], int]] = None,
        u_turn_allowed: bool = True,
        order_destination_by: OrderBy = OrderBy.DIRECTION,
        label_destination_by: LabelBy = LabelBy.TURN,
        order_origin_by: OrderBy = OrderBy.DIRECTION,
    ) -> None:

        super().__init__()
        self._title = title
        self._time_series_odm_records = time_series_odm_records
        self._direction_names = direction_names or {
            k: str(v) for k, v in DEFAULT_CARDINAL_POINT_NAMES.items()
        }
        self._grand_total = grand_total or {}
        self._vehicle_classes_total = vehicle_classes_total or {}
        self._vehicle_classes_percentage = vehicle_classes_percentage or {}
        self._turn_movements_percentage = turn_movements_percentage or {}
        self._total_percentage = total_percentage or {}
        self._phf = phf or {}
        self.u_turn_allowed = u_turn_allowed
        self.order_destination_by = order_destination_by
        self.label_destination_by = label_destination_by
        self.order_origin_by = order_origin_by

    def __eq__(self, other):
        is_equal = super().__eq__(other)
        return is_equal

    @property
    def title(self) -> str:
        return self._title

    @property
    def direction_names(self) -> typing.Dict[CardinalPoint, str]:
        return self._direction_names

    @property
    def time_series_odm_records(
        self,
    ) -> typing.Sequence[
        typing.Tuple[datetime.datetime, typing.Dict[typing.Tuple[str, str], int]]
    ]:
        return self._time_series_odm_records

    @property
    def grand_total(self) -> typing.Optional[typing.Dict[typing.Tuple[str, str], int]]:
        return self._grand_total

    @property
    def vehicle_classes_total(
        self,
    ) -> typing.Optional[typing.Dict[str, typing.Dict[typing.Tuple[str, str], int]]]:
        return self._vehicle_classes_total

    @property
    def vehicle_classes_percentage(
        self,
    ) -> typing.Optional[typing.Dict[str, typing.Dict[typing.Tuple[str, str], int]]]:
        return self._vehicle_classes_percentage

    @property
    def turn_movements_percentage(
        self,
    ) -> typing.Optional[typing.Dict[typing.Tuple[str, str], int]]:
        return self._turn_movements_percentage

    @property
    def total_percentage(
        self,
    ) -> typing.Optional[typing.Dict[typing.Tuple[str, str], int]]:
        return self._total_percentage

    @property
    def phf(self) -> typing.Optional[typing.Dict[typing.Tuple[str, str], int]]:
        return self._phf

    def _write_row_from_dict(
        self,
        heading: str,
        data_dict: typing.Dict[typing.Tuple[str, str], float],
        points_entrance_to_exits: typing.Dict[CardinalPoint, CardinalPoint],
    ):
        self._ws.append(
            (heading,)
            + tuple(
                data_dict.get(
                    (
                        entrance_point_direction,
                        exit_point_direction,
                    ),
                    0,
                )
                for entrance_point_direction in points_entrance_to_exits.keys()
                for exit_point_direction in points_entrance_to_exits[
                    entrance_point_direction
                ]
            )
        )

    def _get_sort_key(self, condition):
        """
        Function to compile the sort key for based on the order by field provided.
        :param condition: Either self.order_origin_by or self.order_destination_by
        :return: sort key
        """

        return lambda x: (
            list(CardinalPoint).index(x[0]) if condition == OrderBy.DIRECTION else x[1]
        )

    def _get_exit_labels(
        self,
        entrance_point_direction: CardinalPoint,
        exit_point_directions: typing.List[CardinalPoint],
    ):
        """
        Compile a list of exit labels based on self.label_destination_by
        while retaining the order.

        :param entrance_point_direction: Entrance point for the corresponding list
        of exit points
        :param exit_point_directions: List of an exit points
        :return: list of exit labels
        """
        return (
            exit_point_directions
            if self.label_destination_by == LabelBy.DIRECTION
            else [
                (
                    str(
                        VERBOSE_NAME_FOR_TURN[
                            entrance_point_direction.get_turn_for_exit_point(
                                exit_point_direction
                            )
                        ]
                    )
                    if self.label_destination_by == LabelBy.TURN
                    else self._direction_names[exit_point_direction]
                )
                for exit_point_direction in exit_point_directions
            ]
        )

    def _write_worksheet(self) -> None:
        # For odm entry lookup
        sorted_points_entrance_to_exits = {
            entrance_point_direction: [
                exit_point_direction
                for exit_point_direction in {
                    key: value
                    for key, value in sorted(
                        self._direction_names.items(),
                        key=self._get_sort_key(self.order_destination_by),
                    )
                }.keys()
                if exit_point_direction != entrance_point_direction
                or self.u_turn_allowed
            ]
            for entrance_point_direction in {
                key: value
                for key, value in sorted(
                    self._direction_names.items(),
                    key=self._get_sort_key(self.order_origin_by),
                )
            }.keys()
        }

        sorted_labels_entrance_to_exits = [
            {
                self._direction_names[entrance_point_direction]: [
                    exit_point_direction
                    for exit_point_direction in self._get_exit_labels(
                        entrance_point_direction, exit_point_directions
                    )
                ]
            }
            for (
                entrance_point_direction,
                exit_point_directions,
            ) in sorted_points_entrance_to_exits.items()
        ]

        n_origin_points = len(sorted_points_entrance_to_exits.keys())
        max_destination_points = max(
            [
                len(exit_points)
                for exit_points in sorted_points_entrance_to_exits.values()
            ]
        )

        self._ws.column_dimensions["A"].width = 30.0
        self._ws.freeze_panes = "B4"
        self._ws.auto_filter.ref = "A3:{}{}".format(
            get_column_letter(n_origin_points * max_destination_points + 1),
            len(self._time_series_odm_records) + 3,
        )

        self._ws["A1"] = gettext("Entrances")
        self._ws["A2"] = gettext("Directions")
        self._ws["A3"] = gettext("Time")
        # header rows
        for i in range(0, n_origin_points):
            # TODO: -Hassan: Decide with markus
            #   - Assuming that due to od filters, some entrance points may have
            #     different number of exit points
            #   - Maybe not the case, not sure... -Hassan
            #   - If all entrances will always have the same number of exit points,
            #     define n_destination_points where n_origin_points are defined:
            #       `n_destination_points = \
            #           len(list(sorted_points_entrance_to_exits.values())[0])`
            if not (
                n_destination_points := len(
                    list(sorted_labels_entrance_to_exits[i].values())[0]
                )
            ):
                continue

            start_col = i * n_destination_points + 2
            end_column = start_col + n_destination_points - 1

            self._ws.cell(row=1, column=start_col).value = list(
                list(obj.keys())[0] for obj in sorted_labels_entrance_to_exits
            )[i]
            self._ws.merge_cells(
                start_row=1,
                end_row=1,
                start_column=start_col,
                end_column=end_column,
            )

            self._ws.cell(row=2, column=start_col).value = gettext(
                "Direction {}"
            ).format(
                str(
                    SHORT_VERBOSE_NAME_FOR_CARDINAL_POINT[
                        list(sorted_points_entrance_to_exits.keys())[i]
                    ]
                )
            )
            self._ws.merge_cells(
                start_row=2,
                end_row=2,
                start_column=start_col,
                end_column=end_column,
            )
            for j, exit_point in enumerate(
                list(sorted_labels_entrance_to_exits[i].values())[0]
            ):
                self._ws.cell(row=3, column=start_col + j).value = exit_point

        row_counter = 3

        # data rows
        for dt, odm_dict in self._time_series_odm_records:
            self._write_row_from_dict(
                locale_date_format(dt),
                odm_dict,
                sorted_points_entrance_to_exits,
            )
            row_counter += 1

        footer_start_row = row_counter + 1
        has_footer = False

        # grand total
        if self._grand_total:
            has_footer = True
            self._write_row_from_dict(
                gettext("Total"),
                self._grand_total,
                sorted_points_entrance_to_exits,
            )
            row_counter += 1

        # ODM relations
        if self._turn_movements_percentage:
            has_footer = True
            self._write_row_from_dict(
                "% {}".format(gettext("Turning movements")),
                self._turn_movements_percentage,
                sorted_points_entrance_to_exits,
            )

            row_counter += 1

            for cell in self._ws["{0}:{0}".format(row_counter)]:
                cell.number_format = "0.0%"

        if self._total_percentage:
            has_footer = True
            self._write_row_from_dict(
                "% {}".format(gettext("Total")),
                self._total_percentage,
                sorted_points_entrance_to_exits,
            )

            row_counter += 1

            for cell in self._ws["{0}:{0}".format(row_counter)]:
                cell.number_format = "0.0%"

        if self._phf:
            has_footer = True
            self._write_row_from_dict(
                gettext("Peak hour factor"),
                self._phf,
                sorted_points_entrance_to_exits,
            )

            row_counter += 1

            for cell in self._ws["{0}:{0}".format(row_counter)]:
                cell.number_format = "0.000"

        # vehicle classes total / percentage
        if self._vehicle_classes_total:
            has_footer = True
            for vehicle_class in self._vehicle_classes_total:
                self._write_row_from_dict(
                    vehicle_class,
                    self._vehicle_classes_total[vehicle_class],
                    sorted_points_entrance_to_exits,
                )

                row_counter += 1

                self._write_row_from_dict(
                    "% {}".format(vehicle_class),
                    self._vehicle_classes_percentage[vehicle_class],
                    sorted_points_entrance_to_exits,
                )

                row_counter += 1

                for cell in self._ws["{0}:{0}".format(row_counter)]:
                    cell.number_format = "0.0%"

        if has_footer:
            # separate footer by row border
            top_thin_border = Border(top=Side(style="thin"))
            for cell in self._ws["{0}:{0}".format(footer_start_row)]:
                cell.border = top_thin_border

            # set footer headline column bold
            footer_end_row = row_counter
            for row in self._ws["A{}:A{}".format(footer_start_row, footer_end_row)]:
                for cell in row:
                    cell.font = Font(bold=True)

    def _get_title(self):
        return self._title


@contextlib.contextmanager
def _monkey_patch_openpyxl_default_font(font):
    import openpyxl.workbook.workbook

    original_font = openpyxl.workbook.workbook.DEFAULT_FONT
    openpyxl.workbook.workbook.DEFAULT_FONT = font
    yield
    openpyxl.workbook.workbook.DEFAULT_FONT = original_font


def create_xls_report(
    file_io: typing.BinaryIO,
    worksheets: typing.Sequence[ReportWorksheet],
    creator: ReportCreator,
    site: ReportMeasuringSite,
    configuration: ReportConfiguration,
) -> None:
    with _monkey_patch_openpyxl_default_font(Font("Arial", 11)):
        wb = Workbook()
        wb.remove(wb.active)

        # always create a "Summary" work sheet
        SummaryWorksheet(creator, site, configuration).generate(wb)
        for report_ws in worksheets:
            report_ws.generate(wb)

        # using `NamedTemporaryFile` is the preferred way according to the
        # openpyxl doc. Saving a workbook to a file like object is not supported.
        with NamedTemporaryFile() as tmp:
            wb.save(tmp.name)
            tmp.seek(0)
            file_io.write(tmp.read())


if __name__ == "__main__":
    from django.conf import settings
    from django.core.wsgi import get_wsgi_application

    if not settings.configured:
        settings.configure()
    get_wsgi_application()

    with open(sys.argv[1], "wb") as f:
        # noinspection PyTypeChecker
        create_xls_report(
            f,
            [
                OdmTimeSeriesWorksheet(**TEST_DATA_ODM_TIME_SERIES_CAR),
                OdmTimeSeriesWorksheet(**TEST_DATA_ODM_TIME_SERIES_TOTAL),
                RawDataWorksheet(**TEST_DATA_RAW),
            ],
            ReportCreator(
                name="Verkehrsplanung",
                email="buettgenbach@stadt-koeln.com",
                city="Köln",
                postal_code="50679",
                country_code="DE",
                street="Willy-Brandt-Platz 2 ",
                phone="+49(0) 221/221-27177",
            ),
            ReportMeasuringSite(
                name="Zentraler Gürtel",
                coordinates=(6.958307, 50.941357),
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
                weekdays=tuple(Weekdays),
                vehicle_classes=(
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
                ),
            ),
        )
