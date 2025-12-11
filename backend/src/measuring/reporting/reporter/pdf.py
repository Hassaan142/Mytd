# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import itertools
import math
import sys
import typing
from abc import ABC, abstractmethod
from collections import OrderedDict, defaultdict

import pandas
import pandas as pd
from django.core.exceptions import ObjectDoesNotExist
from django.utils.translation import gettext_lazy as _
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from measuring.analysis import MeasurementDataAnalysisQuerySet
from measuring.importing.argos import ArgosPolygon
from measuring.reporting.core.base import (
    ReportConfiguration,
    ReportCreator,
    ReportMeasuringSite,
)
from measuring.reporting.core.drawings import CardinalPoint
from measuring.reporting.core.pdf import (
    ExtendedDailyTablePage,
    ExtendedVehicleClassesDailyTablePage,
    ExtendedVehicleClassesTablePage,
    IntersectionDiagramPage,
    PedestrianPolygonSnapshotPage,
    ReportPage,
    SingleOriginIntersectionVehicleClassesDiagramPage,
    SpeedBinsDiagramPage,
    SpeedFiguresDiagramData,
    SpeedFigureTablePage,
    TimeLineChartData,
    TimeLineChartPage,
    VehicleClassesPieDiagramPage,
    VehicleClassesTablePage,
    VehicleClassesTimeDiagramData,
    VehicleClassesTimeDiagramPage,
    VehicleCountByClassTablePage,
    create_pdf_report,
)
from measuring.reporting.core.types import VehicleClasses
from measuring.reporting.reporter.base import MeasurementReporter
from measuring.reporting.reporter.exceptions import EmptyPdfReportException
from measuring.utils.datastructures import (
    MeasuringObjectMultiDirection,
    MeasuringObjectVehicleClass,
)

__all__ = [
    "get_pdf_reporter",
    "ArgosMeasurementPdfReporter",
    "ReportPagesCreator",
    "ODMDiagramPagesCreator",
    "OriginTimeVehicleClassDiagramPagesCreator",
]

pdfmetrics.registerFont(TTFont("DejaVuSans", "DejaVuSans.ttf"))


class ReportPagesCreator(ABC):
    """ """

    def __init__(
        self,
        aqs: MeasurementDataAnalysisQuerySet,
        direction_names: typing.Dict[CardinalPoint, str],
        configuration: typing.Optional[ReportConfiguration] = None,
        direction_names_pedestrians_cls: typing.Dict[CardinalPoint, str] = None,
        pedestrian_polygons_lists: typing.Optional[
            typing.List[typing.List[ArgosPolygon]]
        ] = None,
    ):
        self._aqs = aqs
        self._direction_names = direction_names
        self._direction_names_pedestrians_cls = direction_names_pedestrians_cls
        self._pedestrian_polygons_lists = pedestrian_polygons_lists or []

        self._period = None
        self._vehicle_classes = ReportConfiguration.DEFAULT_VEHICLE_CLASSES
        self._vehicle_classes_names_map = {}
        self._vehicle_classes_group_dict = []

        if configuration is not None:
            self._period = configuration.period
            self._vehicle_classes = configuration.vehicle_classes
            self._vehicle_classes_names_map = configuration.vehicle_classes_names
            self._vehicle_classes_group_dict = configuration.vehicle_classes_group_dict

        self._vehicle_classes_names = tuple(
            self._vehicle_classes_names_map.get(vc.name, vc.name)
            for vc in self._vehicle_classes
        )
        self._vehicle_classes_names_wo_pedestrians = tuple(
            self._vehicle_classes_names_map.get(vc.name, vc.name)
            for vc in self._vehicle_classes
            if vc != VehicleClasses.PEDESTRIAN
        )

        # Pre-filtered aqs objects
        vehicle_classes = [
            MeasuringObjectVehicleClass(vc)
            for vc in self._vehicle_classes
            if vc != VehicleClasses.PEDESTRIAN
        ]
        self._aqs__vehicle_classes = (
            None
            if not vehicle_classes
            else self._aqs.filter_vehicle_classes(vehicle_classes)
        )
        pedestrian_classes = [
            MeasuringObjectVehicleClass(vc)
            for vc in self._vehicle_classes
            if vc == VehicleClasses.PEDESTRIAN
        ]
        self._aqs__pedestrian_class = (
            None
            if not pedestrian_classes
            else self._aqs.filter_vehicle_classes(pedestrian_classes)
        )

    def _get_dt_index(self, freq="15T"):
        if self._period is None:
            return []
        return pd.date_range(
            pd.Timestamp(self._period[0]).floor(
                freq
            ),  # `ReportConfiguration.period` is already localized
            pd.Timestamp(self._period[1]).floor(freq),
            freq=freq,
        )

    @abstractmethod
    def get_report_pages(self) -> typing.List[ReportPage]:
        """return a list of created ReportPage instances"""


class MeasurementPdfReporter(MeasurementReporter):
    def __init__(self, *args, **kwargs):
        kwargs_page_creators = kwargs.pop("page_creators", None)
        super().__init__(*args, **kwargs)
        self._page_creators = kwargs_page_creators or self._report_page_creators

    @property
    @abstractmethod
    def _report_page_creators(self) -> typing.List[typing.Type[ReportPagesCreator]]:
        """return a list of ReportPagesCreator instances"""

    def _get_report_pages(
        self,
        aqs: MeasurementDataAnalysisQuerySet,
        configuration: ReportConfiguration,
        direction_names: typing.Optional[
            typing.Dict[MeasuringObjectMultiDirection, str]
        ] = None,
        direction_names_pedestrians_cls: typing.Optional[
            typing.Dict[MeasuringObjectMultiDirection, str]
        ] = None,
    ) -> typing.List[ReportPage]:
        """return PDF report pages"""
        direction_names = {
            CardinalPoint(p): name for p, name in direction_names.items()
        }
        direction_names_pedestrians_cls = {
            CardinalPoint(p): name
            for p, name in direction_names_pedestrians_cls.items()
        }
        try:
            pedestrian_polygons_lists = [
                ds.polygons for ds in self._measurement.argos_data_sets.all()
            ]
        except ObjectDoesNotExist:
            pedestrian_polygons_lists = None

        pages = [
            page_creator(
                aqs,
                direction_names,
                configuration,
                direction_names_pedestrians_cls=direction_names_pedestrians_cls,
                pedestrian_polygons_lists=pedestrian_polygons_lists,
            ).get_report_pages()
            for page_creator in self._page_creators
        ]
        return list(itertools.chain(*pages))

    def _report(
        self,
        file_io: typing.BinaryIO,
        filtered_aqs: MeasurementDataAnalysisQuerySet,
        creator: ReportCreator,
        site: ReportMeasuringSite,
        configuration: ReportConfiguration,
    ) -> None:
        """implements report generation"""
        report_pages = self._get_report_pages(
            filtered_aqs,
            configuration,
            direction_names=self._alt_direction_names,
            direction_names_pedestrians_cls=self._alt_direction_names_pedestrian_cls,
        )

        if not report_pages:
            raise EmptyPdfReportException("PDF report does not contain any pages")

        create_pdf_report(
            file_io,
            report_pages,
            self._creator,
            site,
            configuration,
        )


class ODMDiagramPagesCreator(ReportPagesCreator):
    """create report ODM diagram pages from analysis query set"""

    def _get_intersection_diagram_pages(
        self,
        odm_df: pandas.DataFrame,
        direction_names: typing.Dict[CardinalPoint, str],
        heading_suffix=None,
    ) -> typing.List[ReportPage]:
        if heading_suffix is None:
            heading_suffix = _("Vehicles")
        # prepare data for intersection diagram pages
        intersect_dia_data = defaultdict(dict)
        intersect_dia_data_total = defaultdict(dict)
        for k, v in odm_df.to_dict("index").items():
            origin, dest = CardinalPoint(k[0].name), CardinalPoint(k[1].name)
            intersect_dia_data[origin][dest] = OrderedDict(
                [
                    (
                        vc.name,
                        v[vc],
                    )
                    for vc in MeasuringObjectVehicleClass
                    if vc in v
                ]
            )
            intersect_dia_data_total[origin][dest] = v["amount"]

        intersect_dia_page = IntersectionDiagramPage(
            intersect_dia_data_total,
            direction_names,
            heading_text=_("Overview Intersection Diagram - {heading_suffix}").format(
                heading_suffix=heading_suffix
            ),
        )

        intersect_single_origin_dia_pages = [
            SingleOriginIntersectionVehicleClassesDiagramPage(
                origin,
                origin_data,
                intersect_dia_data_total[origin],
                direction_names,
                self._vehicle_classes_names_map,
                heading_text=_("Intersection Diagram - {heading_suffix}").format(
                    heading_suffix=heading_suffix
                ),
            )
            for origin, origin_data in intersect_dia_data.items()
        ]
        # noinspection PyTypeChecker
        return [intersect_dia_page] + intersect_single_origin_dia_pages

    def get_report_pages(self) -> typing.List[ReportPage]:
        # Non-Pedestrian Vehicle Classes
        # Get ODM data

        display_pedestrian_pages = False
        odm_df_pedestrians = None
        if self._aqs__pedestrian_class is not None:
            odm_df_pedestrians = self._aqs__pedestrian_class.odm(
                "amount",
                "amount_vehicle_classes",
            )
            display_pedestrian_pages = (
                VehicleClasses.PEDESTRIAN in self._vehicle_classes
                and not odm_df_pedestrians.empty
            )

        vehicle_diagram_pages = []
        if self._aqs__vehicle_classes is not None:
            odm_df_vehicles = self._aqs__vehicle_classes.odm(
                "amount", "amount_vehicle_classes"
            )

            vehicle_diagram_pages = (
                self._get_intersection_diagram_pages(
                    odm_df_vehicles,
                    self._direction_names,
                    heading_suffix=_("Vehicles"),
                )
                if len(odm_df_vehicles) or not display_pedestrian_pages
                else []
            )

        pedestrian_diagram_pages = (
            self._get_intersection_diagram_pages(
                odm_df_pedestrians,
                self._direction_names_pedestrians_cls,
                heading_suffix=_("Pedestrians"),
            )
            if display_pedestrian_pages
            else []
        )
        return vehicle_diagram_pages + pedestrian_diagram_pages


class VehicleClassByCountTablePageReportPagesCreator(ReportPagesCreator):
    """create table with number of objects measured for each vehicle class from
    analysis query set"""

    freq = "15T"
    extended_timestamps = ""
    table_class = VehicleCountByClassTablePage

    def get_report_pages(self) -> typing.List[ReportPage]:
        freq = self.freq

        time_vehicle_class_df = self._aqs.sampled(
            freq, "amount_vehicle_classes", freq_level=1
        )

        total_counts_per_class = time_vehicle_class_df.sum()

        vehicle_class_names_list = []
        vehicle_class_counts_list = []
        for vc in total_counts_per_class.index:
            try:
                vehicle_class_name = self._vehicle_classes_names[
                    self._vehicle_classes.index(vc)
                ]
            except ValueError:
                continue
            count = total_counts_per_class[vc]
            vehicle_class_names_list.append(vehicle_class_name)
            vehicle_class_counts_list.append(count)

        return [
            self.table_class(
                vehicle_class_names_list,
                vehicle_class_counts_list,
            )
        ]


class PedestrianPolygonSnapshotReportPagesCreator(ReportPagesCreator):
    def _serialize_polygons(self, polygons):
        if not polygons:
            return []
        serialized_data = []
        for polygon in polygons:
            serialized_polygon = {
                "name": polygon.name,
                "type": polygon.type,
                "port_lines": [],
            }
            for port_line in polygon.port_lines:
                serialized_port_line = {
                    "x1": port_line.x1,
                    "x2": port_line.x2,
                    "y1": port_line.y1,
                    "y2": port_line.y2,
                    "name": port_line.name,
                    "disabled": port_line.disabled,
                }
                serialized_polygon["port_lines"].append(serialized_port_line)
            serialized_data.append(serialized_polygon)

        return serialized_data

    def get_report_pages(self) -> typing.List[ReportPage]:
        pages = []
        for pedestrian_polygons in self._pedestrian_polygons_lists:
            serialized_polygons = self._serialize_polygons(pedestrian_polygons)

            if not serialized_polygons:
                continue

            pages.append(
                PedestrianPolygonSnapshotPage(port_lines_data=serialized_polygons)
            )
        return pages


class OriginTimeVehicleClassDiagramPagesCreator(ReportPagesCreator):
    """create origin time vehicle class diagram pages from analysis query set"""

    def _get_diagram_pages(
        self,
        time_class_df: pd.DataFrame,
        direction_names: dict,
        dt_index: pd.DatetimeIndex,
        vehicle_classes: list,
        vehicle_classes_names: tuple,
        vehicle_classes_group_mask: list,
        diagrams_per_page=3,
        diagram_title_prefix=None,
    ):
        diagrams_data = []
        for origin in time_class_df.index.unique(level=0):
            df_origin = time_class_df.xs(origin).reindex(dt_index, fill_value=0)
            timestamps = tuple(pd.to_datetime(df_origin.index))

            series = tuple(
                tuple(df_origin[vc].values) for vc in vehicle_classes if vc in df_origin
            )
            direction_name = (
                direction_names[CardinalPoint(origin.name)]
                if direction_names and CardinalPoint(origin.name) in direction_names
                else CardinalPoint(origin.name)
            )
            diagrams_data.append(
                VehicleClassesTimeDiagramData(
                    direction_name,
                    timestamps,
                    series,
                    vehicle_classes,
                    vehicle_classes_names,
                    data_total=sum(df_origin["amount"].values),
                )
            )

        return [
            VehicleClassesTimeDiagramPage(
                *diagrams_data[i : i + diagrams_per_page],
                data_series_groups=(
                    None
                    if not any(vehicle_classes_group_mask)
                    else [
                        [
                            idx
                            for idx, b in enumerate(vehicle_classes_group_mask)
                            if not b
                        ],
                        [idx for idx, b in enumerate(vehicle_classes_group_mask) if b],
                    ]
                ),
                y_axis_max_value=time_class_df.amount.max(),
                title_prefix=diagram_title_prefix,
            )
            for i in range(0, len(diagrams_data), diagrams_per_page)
        ]

    def get_report_pages(self) -> typing.List[ReportPage]:
        freq = "15T"

        dt_index = self._get_dt_index(freq=freq)
        vehicle_diagram_pages = (
            self._get_diagram_pages(
                time_class_df=self._aqs__vehicle_classes.sampled(
                    freq,
                    "amount",
                    "amount_vehicle_classes",
                    group_by="origin",
                    freq_level=1,
                ),
                direction_names=self._direction_names,
                dt_index=dt_index,
                vehicle_classes=[
                    vc
                    for vc in self._vehicle_classes
                    if vc != VehicleClasses.PEDESTRIAN
                ],
                vehicle_classes_names=self._vehicle_classes_names_wo_pedestrians,
                vehicle_classes_group_mask=[
                    self._vehicle_classes_group_dict[vc]
                    for vc in self._vehicle_classes
                    if vc != VehicleClasses.PEDESTRIAN
                ],
                diagram_title_prefix=_("Vehicle"),
            )
            if self._aqs__vehicle_classes is not None
            else []
        )

        pedestrian_diagram_pages = (
            self._get_diagram_pages(
                time_class_df=self._aqs__pedestrian_class.sampled(
                    freq,
                    "amount",
                    "amount_vehicle_classes",
                    group_by="origin",
                    freq_level=1,
                ),
                direction_names=self._direction_names_pedestrians_cls,
                dt_index=dt_index,
                vehicle_classes=[VehicleClasses.PEDESTRIAN],
                vehicle_classes_names=(
                    self._vehicle_classes_names_map.get(VehicleClasses.PEDESTRIAN),
                ),
                vehicle_classes_group_mask=[
                    self._vehicle_classes_group_dict[VehicleClasses.PEDESTRIAN]
                ],
                diagram_title_prefix=_("Pedestrian"),
            )
            if VehicleClasses.PEDESTRIAN in self._vehicle_classes
            and self._aqs__pedestrian_class is not None
            else []
        )

        return vehicle_diagram_pages + pedestrian_diagram_pages


class OriginTimeLineChartPagesCreator(ReportPagesCreator):
    """create origin time line chart pages from analysis query set"""

    def get_report_pages(self) -> typing.List[ReportPage]:
        freq = "15T"
        dt_index = self._get_dt_index(freq=freq)

        time_vehicle_class_df = self._aqs.sampled(
            freq, "amount_vehicle_classes", group_by="origin", freq_level=1
        )

        timestamps = []
        series = []
        directions = []
        cols = tuple(time_vehicle_class_df.keys())

        for origin in time_vehicle_class_df.index.unique(level=0):
            df_origin = time_vehicle_class_df.xs(origin).reindex(dt_index, fill_value=0)
            timestamps.append(tuple(pd.to_datetime(df_origin.index)))
            series.append(tuple(tuple(df_origin[col].values) for col in cols))
            directions.append(
                self._direction_names[CardinalPoint(origin.name)]
                if self._direction_names
                and CardinalPoint(origin.name) in self._direction_names
                else CardinalPoint(origin.name)
            )

        tmp_series = {}
        all_series = []
        for serie in series:
            for serie_index, serie_item in enumerate(serie):
                if serie_index in tmp_series:
                    tmp_series[serie_index].append(serie_item)
                else:
                    tmp_series[serie_index] = [serie_item]
        for k in tmp_series.values():
            all_series.append(list(map(sum, zip(*k))))
        series = series + [all_series]
        directions.append("All directions")
        if timestamps:
            timestamps.append(timestamps[0])

        series.reverse()
        directions.reverse()
        timestamps.reverse()

        return [
            TimeLineChartPage(TimeLineChartData("", timestamps, series, directions))
        ]


class OriginSpeedBinsDiagramPagesCreator(ReportPagesCreator):
    """create origin speed bins diagram pages from analysis query set"""

    def get_report_pages(self) -> typing.List[ReportPage]:
        df_total = self._aqs.aggregated("v_intervals", nan=None, return_raw_df=True)
        df_origin = self._aqs.aggregated(
            "v_intervals", nan=None, group_by="origin", return_raw_df=True
        )
        origins = [lv[0] for lv in df_origin.values] + ["All directions"]
        cols = tuple(df_origin.keys()[1:])
        series = [list(lv[1:]) for lv in df_origin.values] + [
            [lv for lv in df_total.values]
        ]
        return [
            SpeedBinsDiagramPage(
                SpeedFiguresDiagramData("", list(origins), series, cols)
            )
        ]


class OriginPieVehicleClassDiagramPagesCreator(ReportPagesCreator):
    """create pie vehicle class diagram pages from analysis query set"""

    def get_report_pages(self) -> typing.List[ReportPage]:
        freq = "15T"
        dt_index = self._get_dt_index(freq=freq)

        time_vehicle_class_df = self._aqs.sampled(
            freq, "amount", "amount_vehicle_classes", group_by="origin", freq_level=1
        )

        diagrams_data = []

        for origin in time_vehicle_class_df.index.unique(level=0):
            df_origin = time_vehicle_class_df.xs(origin).reindex(dt_index, fill_value=0)
            timestamps = tuple(pd.to_datetime(df_origin.index))
            series = tuple(
                tuple(df_origin[vc].values)
                for vc in self._vehicle_classes
                if vc in df_origin
            )
            direction_name = CardinalPoint(origin.name)
            if self._direction_names and direction_name in self._direction_names:
                direction_name = self._direction_names[CardinalPoint(origin.name)]
            diagrams_data.append(
                VehicleClassesTimeDiagramData(
                    direction_name,
                    timestamps,
                    series,
                    self._vehicle_classes,
                    self._vehicle_classes_names,
                    data_total=sum(df_origin["amount"].values),
                )
            )

        diagrams_per_page = 3
        return [
            VehicleClassesPieDiagramPage(
                *diagrams_data[i : i + diagrams_per_page],
                data_series_groups=[
                    [
                        idx
                        for idx, b in enumerate(self._vehicle_classes_group_dict)
                        if not b
                    ],
                    [
                        idx
                        for idx, b in enumerate(self._vehicle_classes_group_dict)
                        if b
                    ],
                ],
            )
            for i in range(0, len(diagrams_data), diagrams_per_page)
        ]


class OriginTableVehicleClassPagesCreator(ReportPagesCreator):
    """create table with number of objects measured for each vehicle class
    from an analysis query set"""

    freq = "15T"
    extended_timestamps = ""
    table_class = VehicleClassesTablePage

    def get_report_pages(self) -> typing.List[ReportPage]:
        freq = self.freq
        dt_index = self._get_dt_index(freq=freq)

        time_vehicle_class_df = self._aqs.sampled(
            freq, "amount_vehicle_classes", group_by="origin", freq_level=1
        )

        diagrams_data = []
        diagrams_per_page = 1
        timestamps_per_page = 20

        for origin in time_vehicle_class_df.index.unique(level=0):
            df_origin = time_vehicle_class_df.xs(origin).reindex(dt_index, fill_value=0)
            timestamps = tuple(pd.to_datetime(df_origin.index))
            series = tuple(
                tuple(df_origin[vc].values)
                for vc in self._vehicle_classes
                if vc in df_origin
            )
            direction_name = CardinalPoint(origin.name)
            if self._direction_names and direction_name in self._direction_names:
                direction_name = self._direction_names[CardinalPoint(origin.name)]
            ts_from = 0
            for tp in range(math.ceil(len(timestamps) / timestamps_per_page + 1)):
                ts_to = (tp + 1) * timestamps_per_page + 1
                if timestamps[ts_from:ts_to]:
                    diagrams_data.append(
                        VehicleClassesTimeDiagramData(
                            "{} / Page {}".format(direction_name, tp + 1),
                            timestamps[ts_from:ts_to],
                            series,
                            self._vehicle_classes,
                            self._vehicle_classes_names,
                        )
                    )
                ts_from = ts_to
        return [
            self.table_class(
                *diagrams_data[i : i + diagrams_per_page],
                extended_timestamps=self.extended_timestamps,
            )
            for i in range(0, len(diagrams_data), diagrams_per_page)
        ]


class OriginExtendedTimeSlotTableVehicleClassPagesCreator(
    OriginTableVehicleClassPagesCreator
):
    freq = "180T"
    extended_timestamps = "180T"
    table_class = ExtendedVehicleClassesDailyTablePage


class OriginExtendedTablePagesCreator(ReportPagesCreator):
    """create table with number of objects measured for each vehicle class,
    speed figure and speed bins from an analysis query set"""

    freq = "15T"
    extended_timestamps = ""
    table_class = ExtendedVehicleClassesTablePage

    def get_report_pages(self) -> typing.List[ReportPage]:
        freq = self.freq
        dt_index = self._get_dt_index(freq=freq)

        total_aggregates = (
            "amount",
            "vmin",
            "vmax",
            "vavg",
            "v_percentiles",
            "v_intervals",
        )
        time_aggregates_df = self._aqs.sampled(
            freq,
            *total_aggregates,
            freq_level=1,
            group_by="origin",
            do_not_sort_cols=True,
        )

        diagrams_data = []
        diagrams_per_page = 1
        timestamps_per_page = 20

        for origin in time_aggregates_df.index.unique(level=0):
            df_origin = time_aggregates_df.xs(origin).reindex(dt_index, fill_value=0)
            timestamps = tuple(pd.to_datetime(df_origin.index))
            series = tuple(
                tuple(df_origin[vc].values)
                for vc in self._vehicle_classes
                if vc in df_origin
            )
            direction_name = CardinalPoint(origin.name)
            if self._direction_names and direction_name in self._direction_names:
                direction_name = self._direction_names[CardinalPoint(origin)]
            ts_from = 0
            for tp in range(math.ceil(len(timestamps) / timestamps_per_page + 1)):
                ts_to = (tp + 1) * timestamps_per_page + 1
                if timestamps[ts_from:ts_to]:
                    diagrams_data.append(
                        VehicleClassesTimeDiagramData(
                            "{} / Page {}".format(direction_name, tp + 1),
                            timestamps[ts_from:ts_to],
                            series,
                            self._vehicle_classes,
                            self._vehicle_classes_names,
                        )
                    )
                ts_from = ts_to
        return [
            self.table_class(
                *diagrams_data[i : i + diagrams_per_page],
                extended_timestamps=self.extended_timestamps,
            )
            for i in range(0, len(diagrams_data), diagrams_per_page)
        ]


class OriginExtendedTimeSlotTablePagesCreator(OriginExtendedTablePagesCreator):
    freq = "180T"
    extended_timestamps = "180T"
    table_class = ExtendedDailyTablePage


class OriginTableSpeedFigurePagesCreator(ReportPagesCreator):
    """create table with number of objects measured for each speed figure
    from an analysis query set"""

    def get_report_pages(self) -> typing.List[ReportPage]:
        df_total = self._aqs.aggregated(
            "amount", "vmin", "vmax", "vavg", "v_percentiles", nan=None
        )
        df_origin = self._aqs.aggregated(
            "amount",
            "vmin",
            "vmax",
            "vavg",
            "v_percentiles",
            nan=None,
            group_by="origin",
        )
        origins = ["All directions"] + list(df_origin.index.unique(level=0))
        cols = tuple(df_origin.keys())
        series = tuple(
            tuple(
                [int(df_total[col]) if df_total[col] is not None else 0]
                + list(df_origin[col].values)
            )
            for col in cols
        )
        diagrams_data = [SpeedFiguresDiagramData("", list(origins), series, cols)]
        return [
            SpeedFigureTablePage(*diagrams_data, speed_metric=self._aqs.speed_metric)
        ]


class ArgosMeasurementPdfReporter(MeasurementPdfReporter):
    """report ARGOS measurements"""

    @property
    def _report_page_creators(self) -> typing.List[typing.Type[ReportPagesCreator]]:
        """
        In case there are only 2 directions given create a speed reporting report
        instead of a "normal" report.
        """
        if self._measurement.data_is_speed_measured:
            # TODO: -HAA: figure out if any of these other pages need pedestrian data
            return [
                ODMDiagramPagesCreator,
                OriginTimeVehicleClassDiagramPagesCreator,
                OriginPieVehicleClassDiagramPagesCreator,
                VehicleClassByCountTablePageReportPagesCreator,
                # OriginTableVehicleClassPagesCreator,  # TODO: improve appearance
                # OriginExtendedTimeSlotTableVehicleClassPagesCreator,  # TODO: impr...
                # OriginTableSpeedFigurePagesCreator,  # TODO: improve appearance
                # OriginTimeLineChartPagesCreator,  # TODO: improve appearance
                OriginSpeedBinsDiagramPagesCreator,
                # OriginExtendedTablePagesCreator,  # TODO: improve appearance
                # OriginExtendedTimeSlotTablePagesCreator,  # TODO: improve appearance
            ]
        return [
            ODMDiagramPagesCreator,
            PedestrianPolygonSnapshotReportPagesCreator,
            OriginTimeVehicleClassDiagramPagesCreator,
            OriginPieVehicleClassDiagramPagesCreator,
            VehicleClassByCountTablePageReportPagesCreator,
        ]


def get_pdf_reporter(instrument_type: str, *args, **kwargs) -> MeasurementPdfReporter:
    return getattr(
        sys.modules[__name__],
        "{}{}".format(instrument_type.title(), MeasurementPdfReporter.__name__),
    )(*args, **kwargs)
