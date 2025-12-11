# -*- coding: utf-8 -*-
""" """
from __future__ import annotations

import collections
import datetime
import itertools
import math
import sys
import typing
from abc import ABC, abstractmethod

import numpy as np
import pandas as pd
from django.db.models import F
from django.db.models.functions import Round
from django.utils.translation import gettext as _

from measuring.analysis import MeasurementDataAnalysisQuerySet
from measuring.reporting.core.base import (
    DayTimes,
    ReportConfiguration,
    ReportCreator,
    ReportMeasuringSite,
)
from measuring.reporting.core.types import VehicleClasses
from measuring.reporting.core.xls import (
    OdmTimeSeriesWorksheet,
    RawDataSpeedWorksheet,
    RawDataWorksheet,
    ReportWorksheet,
    create_xls_report,
)
from measuring.reporting.core.xls_util import (
    CardinalPoint,
    VehicleClassOTSWorksheetKwargsGenerator,
)
from measuring.reporting.reporter.base import MeasurementReporter
from measuring.utils.datastructures import MeasuringObjectMultiDirection
from utils.django.sql.functions import TypeFreq
from utils.pandas import replace_df_nan

__all__ = [
    "get_xls_reporter",
    "ArgosMeasurementXlsReporter",
    "ReportSheetsCreator",
    "OdmTimeSeriesWorksheetCreator",
    "RawDataWorksheetCreator",
]


class ReportSheetsCreator(ABC):
    """ """

    def __init__(
        self,
        aqs: MeasurementDataAnalysisQuerySet,
        direction_names: typing.Dict[CardinalPoint, str],
        direction_names_pedestrians_cls: typing.Dict[CardinalPoint, str] = None,
        configuration: typing.Optional[ReportConfiguration] = None,
    ):
        self._aqs = aqs
        self._direction_names = direction_names or {}
        self._direction_names_pedestrian_cls = direction_names_pedestrians_cls or {}
        self._direction_names_by_vehicle_class = {
            VehicleClasses.PEDESTRIAN: direction_names_pedestrians_cls or {}
        }

        self._period = None
        self._time_interval = ReportConfiguration.DEFAULT_TIME_INTERVAL
        self._day_times = ReportConfiguration.DEFAULT_DAY_TIMES
        self._vehicle_classes = ReportConfiguration.DEFAULT_VEHICLE_CLASSES
        self._vehicle_classes_names = {}

        if configuration is not None:
            self._period = configuration.period
            self._time_interval = configuration.time_interval
            self._vehicle_classes = configuration.vehicle_classes
            self._day_times = configuration.day_times
            self._vehicle_classes_names = configuration.vehicle_classes_names

    @abstractmethod
    def get_report_sheets(self) -> typing.List[ReportWorksheet]:
        """return a list of created ReportWorksheet instances"""

    def _period_date_range(self, freq: TypeFreq) -> pd.DatetimeIndex:
        if not self._period:
            return pd.DatetimeIndex([], freq=freq)

        assert (
            isinstance(self._period, collections.abc.Sequence)
            and len(self._period) == 2
            and isinstance(self._period[0], datetime.datetime)
            and isinstance(self._period[1], datetime.datetime)
        ), "Configuration period must be tuple of start and end `datetime.datetime`."

        return pd.date_range(
            # `ReportConfiguration.period` is already localized
            pd.Timestamp(self._period[0]).floor(freq),
            pd.Timestamp(self._period[1]).floor(freq),
            freq=freq,
        )


class MeasurementXlsReporter(MeasurementReporter):
    def __init__(self, *args, **kwargs):
        kwargs_sheet_creators = kwargs.pop("sheet_creators", None)
        super().__init__(*args, **kwargs)
        self._is_speed_measurement = self._measurement.data_is_speed_measured
        self._sheet_creators = kwargs_sheet_creators or self._report_sheet_creators

    @property
    @abstractmethod
    def _report_sheet_creators(self) -> typing.List[typing.Type[ReportSheetsCreator]]:
        """return a list of ReportSheetsCreator instances"""

    def _get_report_sheets(
        self,
        aqs: MeasurementDataAnalysisQuerySet,
        configuration: ReportConfiguration,
        direction_names: typing.Optional[
            typing.Dict[MeasuringObjectMultiDirection, str]
        ] = None,
        direction_names_pedestrian_cls: typing.Optional[
            typing.Dict[MeasuringObjectMultiDirection, str]
        ] = None,
    ) -> typing.List[ReportWorksheet]:
        """return XLS report worksheets"""
        direction_names = {
            CardinalPoint(p): name for p, name in direction_names.items()
        }
        direction_names_pedestrian_cls = {
            CardinalPoint(p): name for p, name in direction_names_pedestrian_cls.items()
        }
        sheets = [
            sheet_creator(
                aqs, direction_names, direction_names_pedestrian_cls, configuration
            ).get_report_sheets()
            for sheet_creator in self._sheet_creators
        ]
        return list(itertools.chain(*sheets))

    def _report(
        self,
        file_io: typing.BinaryIO,
        filtered_aqs: MeasurementDataAnalysisQuerySet,
        creator: ReportCreator,
        site: ReportMeasuringSite,
        configuration: ReportConfiguration,
    ) -> None:
        create_xls_report(
            file_io,
            self._get_report_sheets(
                filtered_aqs,
                configuration,
                self._alt_direction_names,
                direction_names_pedestrian_cls=self._alt_direction_names_pedestrian_cls,
            ),
            self._creator,
            site,
            configuration,
        )


class RawDataWorksheetCreator(ReportSheetsCreator):
    """Create raw data ODM matrix worksheet."""

    def get_report_sheets(self) -> typing.List[ReportWorksheet]:

        raw_data_df = self._aqs.sampled(
            self._time_interval, group_by=["origin", "destination", "vehicle_class"]
        )
        return [
            RawDataWorksheet(
                self._direction_names,
                self._period_date_range(self._time_interval),
                self._vehicle_classes,
                self._vehicle_classes_names,
                raw_data_df.to_dict()["amount"],
                self._direction_names_by_vehicle_class,
            )
        ]


class RawDataSpeedWorksheetCreator(ReportSheetsCreator):
    """Create raw data worksheet for a speed measurement"""

    def get_report_sheets(self) -> typing.List[ReportWorksheet]:
        return [
            RawDataSpeedWorksheet(
                list(
                    self._aqs.query_set.values(
                        "sampled_time",
                        "origin",
                        "destination",
                        "vehicle_class",
                    )
                    .annotate(
                        speed=Round(
                            F(self._aqs.query_set.speed_field.name)
                            * self._aqs.sm_conversion_multiplier,
                            2,
                        ),
                    )
                    .reverse()
                ),
                speed_metric=self._aqs.speed_metric,
                vehicle_classes_names=self._vehicle_classes_names,
            )
        ]


class OdmTimeSeriesWorksheetCreator(ReportSheetsCreator):
    """
    Create time sampled ODM matrix worksheets. One sheet for each vehicle
    class + total volume sheet + peak hour morning sheet + peek hour afternoon sheet
    """

    _PEAK_HOUR_FREQ = "15Min"

    def _create_sheet_from_df(
        self,
        df: pd.DataFrame,
        title: str,
        summary: bool = False,
        summary_phf: bool = False,
        df_vehicle_classes_for_summary: pd.DataFrame = None,
        current_vehicle_class: VehicleClasses = None,
    ) -> OdmTimeSeriesWorksheet:

        data = list(df.to_dict("index", collections.OrderedDict).items())

        summary_kwargs = {}
        if summary:
            df_sum = df.sum()
            summary_kwargs["grand_total"] = df_sum.to_dict()
            summary_kwargs["turn_movements_percentage"] = replace_df_nan(
                df_sum / df_sum.groupby(level=0).sum(), None
            ).to_dict()
            summary_kwargs["total_percentage"] = replace_df_nan(
                df_sum / df_sum.sum(), None
            ).to_dict()
            if summary_phf:

                def phf(column):
                    max_value = column.max()
                    max_index = column.idxmax()
                    day_of_max = max_index.date()
                    day_sum = column[column.index.date == day_of_max].sum()
                    return (day_sum / (max_value * 4)) if max_value != 0 else None

                phf_dict = df.apply(phf, axis=0).to_dict()
                summary_kwargs["phf"] = {
                    k: (None if isinstance(v, float) and np.isnan(v) else v)
                    for k, v in phf_dict.items()
                }

            if (
                df_vehicle_classes_for_summary is not None
                and not df_vehicle_classes_for_summary.empty
            ):
                df_vehicle_classes_total = df_vehicle_classes_for_summary.groupby(
                    level=0
                ).sum()
                summary_kwargs["vehicle_classes_total"] = {
                    self._vehicle_classes_names[vc]: value
                    for vc, value in df_vehicle_classes_total.to_dict("index").items()
                }
                summary_kwargs["vehicle_classes_percentage"] = {
                    self._vehicle_classes_names[vc]: value
                    for vc, value in replace_df_nan(
                        df_vehicle_classes_total / df_sum, None
                    )
                    .to_dict("index")
                    .items()
                }

        vehicle_class_kwargs = {}
        if current_vehicle_class:
            kwargs_generator = VehicleClassOTSWorksheetKwargsGenerator(
                current_vehicle_class
            )
            vehicle_class_kwargs = kwargs_generator.get_kwargs()

        # Probably only send pedestrian directions in a special scenario
        # instead of passing it to every worksheet object
        return OdmTimeSeriesWorksheet(
            title,
            self._direction_names_by_vehicle_class.get(
                current_vehicle_class, self._direction_names
            ),
            data,
            **summary_kwargs,
            **vehicle_class_kwargs,
        )

    def _get_peak_hour_frame(
        self, df: pd.DataFrame, series_hour_rolling_sums: pd.Series
    ) -> typing.Optional[pd.DataFrame]:
        peak_hours_dfs = []
        # split `DataFrame` by day
        # noinspection PyUnresolvedReferences
        for __, series_day in series_hour_rolling_sums.groupby(
            series_hour_rolling_sums.index.day
        ):
            # get the peak hour for each day
            peak_hour = series_day.idxmax()
            # filter only the peak hour from the day cut `DataFrame`
            # noinspection PyArgumentList
            peak_hours_dfs.append(
                df.loc[
                    (df.index.get_level_values("sampled_time") >= peak_hour)
                    & (
                        df.index.get_level_values("sampled_time")
                        < peak_hour + pd.DateOffset(hours=1)
                    )
                ]
            )

        # return a `DataFrame` which only includes the peak hour rows for each day
        if peak_hours_dfs:
            return pd.concat(peak_hours_dfs)

    def _create_vehicle_class_sheets(
        self, df: pd.DataFrame
    ) -> typing.Generator[OdmTimeSeriesWorksheet]:
        for vehicle_class in df.index.unique(level=0):
            df_vc = df.xs(vehicle_class)
            df_vc = df_vc.resample(self._time_interval).sum()
            yield self._create_sheet_from_df(
                df_vc,
                str(self._vehicle_classes_names[vehicle_class]),
                current_vehicle_class=VehicleClasses[vehicle_class],
            )

    def _create_sum_sheet(
        self,
        df: pd.DataFrame,
    ) -> OdmTimeSeriesWorksheet:
        df_sum = df.groupby(level="sampled_time", axis=0).sum()
        df_sum = df_sum.resample(self._time_interval).sum()
        return self._create_sheet_from_df(
            df_sum,
            _("Total volume vehicle bins"),
            summary=True,
            df_vehicle_classes_for_summary=df,
        )

    def _create_peak_hour_sheet(
        self,
        df: pd.DataFrame,
        series_hour_rolling_sums: pd.Series,
        day_time: DayTimes,
        title: str,
    ) -> typing.Optional[OdmTimeSeriesWorksheet]:
        # noinspection PyUnresolvedReferences
        series_hour_rolling_sums = series_hour_rolling_sums.between_time(
            *self._day_times[day_time], inclusive="left"
        )

        df = self._get_peak_hour_frame(df, series_hour_rolling_sums)
        if df is not None:
            return self._create_sheet_from_df(
                df.groupby(
                    df.index.get_level_values("sampled_time").floor(
                        self._PEAK_HOUR_FREQ
                    )
                ).sum(),
                title,
                summary=True,
                summary_phf=True,
                df_vehicle_classes_for_summary=df,
            )

    def _create_peak_hour_morning_sheet(
        self, df: pd.DataFrame, series_hour_rolling_sums: pd.Series
    ) -> typing.Optional[OdmTimeSeriesWorksheet]:
        return self._create_peak_hour_sheet(
            df, series_hour_rolling_sums, DayTimes.MORNING, _("Peak hour morning")
        )

    def _create_peak_hour_afternoon_sheet(
        self, df: pd.DataFrame, series_hour_rolling_sums: pd.Series
    ) -> typing.Optional[OdmTimeSeriesWorksheet]:
        return self._create_peak_hour_sheet(
            df, series_hour_rolling_sums, DayTimes.AFTERNOON, _("Peak hour afternoon")
        )

    def _create_peak_hour_evening_sheet(
        self, df: pd.DataFrame, series_hour_rolling_sums: pd.Series
    ) -> typing.Optional[OdmTimeSeriesWorksheet]:
        return self._create_peak_hour_sheet(
            df, series_hour_rolling_sums, DayTimes.EVENING, _("Peak hour evening")
        )

    def _get_origin_sub_totals(
        self, df: pd.DataFrame
    ) -> typing.Dict[pd.Timestamp, typing.Dict[MeasuringObjectMultiDirection, int]]:
        """Unused, should be cleaned out"""
        df_sum_origin = df.groupby(level="origin", axis=1).sum()
        # noinspection PyUnresolvedReferences
        df_sum_origin[MeasuringObjectMultiDirection.ALL] = df.sum(axis=1)
        return df_sum_origin.to_dict("index")

    def get_report_sheets(self) -> typing.List[ReportWorksheet]:
        freq_gcd = datetime.timedelta(
            seconds=math.gcd(
                int(pd.to_timedelta(self._PEAK_HOUR_FREQ).total_seconds()),
                int(pd.to_timedelta(self._time_interval).total_seconds()),
            )
        )
        df = self._aqs.sampled(
            freq_gcd,
            group_by=["vehicle_class"],
            freq_level=1,
            pivot_by=["origin", "destination"],
        )

        index = pd.MultiIndex.from_product(
            [
                [vc.value for vc in self._vehicle_classes],
                self._period_date_range(freq_gcd),
            ],
            names=df.index.names,
        )
        direction_names = dict(self._direction_names)
        direction_names.update(self._direction_names_pedestrian_cls)
        columns = pd.MultiIndex.from_product(
            [[c.value for c in direction_names.keys()]] * 2,
            names=df.columns.names,
        )

        df = df.reindex(index, fill_value=0)
        df = df.reindex(columns, axis=1, fill_value=0)

        index_has_pedestrians = (
            len(
                df[
                    df.index.get_level_values("vehicle_class").str.contains(
                        VehicleClasses.PEDESTRIAN.name
                    )
                ]
            )
            > 0
        )

        df_without_pedestrian_class = (
            df.drop(VehicleClasses.PEDESTRIAN.name) if index_has_pedestrians else df
        )

        index_has_bicycles = (
            len(
                df[
                    df.index.get_level_values("vehicle_class").str.contains(
                        VehicleClasses.BICYCLE.name
                    )
                ]
            )
            > 0
        )

        df_without_pedestrian_and_bicycle_class = (
            df_without_pedestrian_class.drop(VehicleClasses.BICYCLE.name)
            if index_has_bicycles
            else df_without_pedestrian_class
        )

        if df.empty:
            return []
            # # Workaround as long as the analysis does not consider dtypes (matching
            # query fields to dtypes)
            # df = df.set_index(index)
            # df.columns = columns

        sheets = list(self._create_vehicle_class_sheets(df))
        sheets.append(self._create_sum_sheet(df_without_pedestrian_and_bicycle_class))

        if df_without_pedestrian_and_bicycle_class.empty:
            return sheets

        series_hour_rolling_sums = (
            (
                df_without_pedestrian_and_bicycle_class.sum(axis=1).resample(
                    "15T", level="sampled_time"
                )
            )
            .sum()
            .iloc[::-1]
            .rolling(window="1H", min_periods=1)
            .sum()
            .iloc[::-1]
        )

        ph_morning_sheet = self._create_peak_hour_morning_sheet(
            df_without_pedestrian_and_bicycle_class, series_hour_rolling_sums
        )
        if ph_morning_sheet:
            sheets.append(ph_morning_sheet)
        ph_afternoon_sheet = self._create_peak_hour_afternoon_sheet(
            df_without_pedestrian_and_bicycle_class, series_hour_rolling_sums
        )
        if ph_afternoon_sheet:
            sheets.append(ph_afternoon_sheet)
        ph_evening_sheet = self._create_peak_hour_evening_sheet(
            df_without_pedestrian_and_bicycle_class, series_hour_rolling_sums
        )
        if ph_evening_sheet:
            sheets.append(ph_evening_sheet)

        return sheets


class ArgosMeasurementXlsReporter(MeasurementXlsReporter):
    """report ARGOS measurements"""

    @property
    def _report_sheet_creators(self) -> typing.List[typing.Type[ReportSheetsCreator]]:
        if self._is_speed_measurement:
            return [RawDataSpeedWorksheetCreator]
        return [OdmTimeSeriesWorksheetCreator, RawDataWorksheetCreator]


def get_xls_reporter(instrument_type: str, *args, **kwargs) -> MeasurementXlsReporter:
    return getattr(
        sys.modules[__name__],
        "{}{}".format(instrument_type.title(), MeasurementXlsReporter.__name__),
    )(*args, **kwargs)
