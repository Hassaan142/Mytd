# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import datetime
import typing
from abc import ABC, abstractmethod

from django.utils import timezone

from measuring.analysis import AggregateIntervalsType, MeasurementDataAnalysisQuerySet
from measuring.reporting.core.base import (
    ReportConfiguration,
    ReportCreator,
    ReportMeasuringSite,
)
from measuring.reporting.core.types import VehicleClasses, Weekdays
from measuring.utils.datastructures import (
    MeasuringObjectMultiDirection,
    MeasuringObjectVehicleClass,
    VehicleGroup,
)


class MeasurementReporter(ABC):
    def __init__(
        self,
        measurement,
        creator: ReportCreator,
        period: typing.Optional[
            typing.Tuple[datetime.datetime, datetime.datetime]
        ] = None,
        time_frame: typing.Optional[typing.Tuple[datetime.time, datetime.time]] = None,
        time_interval: typing.Optional[datetime.timedelta] = None,
        weekdays: typing.Optional[typing.Sequence[Weekdays]] = None,
        vehicle_classes: typing.Optional[typing.Sequence[VehicleClasses]] = None,
        vehicle_groups: typing.Optional[
            typing.Dict[VehicleClasses, VehicleGroup]
        ] = None,
        alt_site_name: typing.Optional[str] = None,
        alt_direction_names: typing.Optional[
            typing.Dict[MeasuringObjectMultiDirection, str]
        ] = None,
        alt_direction_names_pedestrians_cls: typing.Optional[
            typing.Dict[MeasuringObjectMultiDirection, str]
        ] = None,
        speed_metric: str = "km/h",
        speed_intervals: typing.Optional[AggregateIntervalsType] = None,
    ):

        self._measurement = measurement
        self._creator = creator
        self._period = (
            (
                period[0]
                if period
                and period[0]
                and measurement.data_start
                and period[0] > measurement.data_start
                else measurement.data_start
            ),
            (
                period[1]
                if period
                and period[1]
                and measurement.data_end
                and period[1] < measurement.data_end
                else measurement.data_end
            ),
        )
        self._time_frame = time_frame
        self._time_interval = time_interval
        self._weekdays = weekdays
        self._vehicle_classes = vehicle_classes
        self._vehicle_groups = vehicle_groups

        self._alt_direction_names = {}
        if alt_direction_names is None:
            alt_direction_names = {}
        for direction, name in measurement.get_clean_direction_names().items():
            self._alt_direction_names[direction] = alt_direction_names.get(
                direction, name or direction.value
            )

        self._alt_direction_names_pedestrian_cls = {}
        if alt_direction_names_pedestrians_cls is None:
            alt_direction_names_pedestrians_cls = {}
        for (
            direction,
            name,
        ) in measurement.get_clean_pedestrian_direction_names().items():
            self._alt_direction_names_pedestrian_cls[direction] = (
                alt_direction_names_pedestrians_cls.get(
                    direction, name or direction.value
                )
            )

        self._alt_site_name = alt_site_name
        self._speed_metric = speed_metric
        self._speed_intervals = speed_intervals

    @property
    def _period_localtime(self):
        return (
            timezone.localtime(self._period[0]),
            timezone.localtime(self._period[1]),
        )

    def _get_filtered_aqs(self) -> MeasurementDataAnalysisQuerySet:
        vehicle_classes = (
            None
            if self._vehicle_classes is None
            else [MeasuringObjectVehicleClass(vc.value) for vc in self._vehicle_classes]
        )

        return (
            self._measurement.analyze(
                speed_metric=self._speed_metric,
                speed_intervals=self._speed_intervals,
                vehicle_groups=self._vehicle_groups,
            )
            .filter_period(self._period)
            .filter_time_frame(self._time_frame)
            .filter_weekdays(self._weekdays)
            .filter_vehicle_classes(vehicle_classes)
        )

    def _get_report_configuration(self) -> ReportConfiguration:
        remove_pedestrians_class_data = (
            (
                not self._measurement.data_set.upload.configuration_parsed.polygon_mode
                or not self._measurement.data_set.polygons
            )
            if hasattr(self._measurement, "upload")
            else False
        )

        vehicle_classes = [
            vehicle_class
            for vehicle_class in tuple(
                self._vehicle_classes or tuple(VehicleClasses.europe_without_groups)
            )
            if vehicle_class != VehicleClasses.PEDESTRIAN
            or not remove_pedestrians_class_data
        ]
        return ReportConfiguration(
            timezone=timezone.get_current_timezone_name(),
            period=self._period_localtime,
            time_frame=(
                self._time_frame
                if self._time_frame and all(self._time_frame)
                else (
                    datetime.time.min,
                    datetime.time.max,
                )
            ),
            time_interval=self._time_interval or datetime.timedelta(hours=1),
            weekdays=self._weekdays or tuple(Weekdays),
            vehicle_classes=vehicle_classes,
            vehicle_groups={
                vehicle_group_id: vehicle_group.name
                for vehicle_group_id, vehicle_group in (
                    self._vehicle_groups or {}
                ).items()
            },
        )

    def _get_report_site(
        self, f_snapshot: typing.BinaryIO = None, f_static_map: typing.BinaryIO = None
    ) -> ReportMeasuringSite:
        measuring_site = self._measurement.measuring_site
        site_name = self._alt_site_name or (
            measuring_site.name
            if measuring_site
            else (
                "{}, {}".format(
                    self._measurement.coordinates.y, self._measurement.coordinates.x
                )
                if self._measurement.coordinates
                else None
            )
        )

        return ReportMeasuringSite(
            name=site_name,
            coordinates=(
                []
                if measuring_site.coordinates is None
                else (measuring_site.coordinates.x, measuring_site.coordinates.y)
            ),
            snapshot_f=f_snapshot,
            street_map_f=f_static_map,
        )

    @abstractmethod
    def _report(
        self,
        file_io: typing.BinaryIO,
        filtered_aqs: MeasurementDataAnalysisQuerySet,
        creator: ReportCreator,
        site: ReportMeasuringSite,
        configuration: ReportConfiguration,
    ) -> None:
        """implements report generation"""

    def report(self, file_io: typing.BinaryIO) -> None:
        measuring_site = self._measurement.measuring_site

        try:
            f_snapshot = (
                self._measurement.snapshot.open("rb")
                if self._measurement.snapshot
                else None
            )
        except IOError:
            f_snapshot = None

        try:
            f_static_map = (
                measuring_site.static_map.open("rb")
                if measuring_site and measuring_site.static_map
                else None
            )
        except FileNotFoundError:
            f_static_map = None

        configuration = self._get_report_configuration()
        site = self._get_report_site(f_snapshot, f_static_map)

        self._report(
            file_io, self._get_filtered_aqs(), self._creator, site, configuration
        )

        if f_snapshot:
            f_snapshot.close()
        if f_static_map:
            f_static_map.close()
