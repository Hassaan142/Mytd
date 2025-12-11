# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import collections
import datetime
import functools
import itertools
import operator
import re
import typing
from datetime import timedelta

import numpy as np
import pandas as pd
from django.db.models import (
    Aggregate,
    Case,
    Count,
    F,
    Func,
    IntegerField,
    Max,
    Min,
    Q,
    QuerySet,
    Sum,
    When,
    Window,
)
from django.db.models.functions import Coalesce

from measuring.data.managers import (
    ArgosMeasurementObjectQuerySet,
    DayTimes,
    DayTimesType,
    MeasurementObjectQuerySet,
)
from measuring.model_fields import MeasuringObjectVehicleClassField
from measuring.utils.datastructures import MeasuringObjectVehicleClass, VehicleGroup
from utils.django.fields import DjangoEnumField
from utils.django.sql.aggregates import Percentile
from utils.django.sql.functions import TypeFreq
from utils.pandas import replace_df_nan
from utils.queryset import DataFrameQuerySet

PeriodType = typing.Tuple[datetime.datetime, datetime.datetime]
StartDateOrPeriodType = typing.Union[PeriodType, datetime.datetime]
TimeFrameType = typing.Tuple[datetime.time, datetime.time]
StartTimeOrTimeFrameType = typing.Union[TimeFrameType, datetime.time]
AggregateIntervalsType = typing.Dict[str, typing.Tuple[int, int]]


__all__ = [
    "MeasurementDataAnalysisQuerySet",
    "DayTimes",
    "DayTimesType",
    "PeriodType",
    "StartDateOrPeriodType",
    "TimeFrameType",
    "StartTimeOrTimeFrameType",
    "AggregateIntervalsType",
]


class TruncQuarterHour(Func):
    function = "date_trunc"
    template = (
        "date_trunc('hour', %(expressions)s) + interval '1 minute' *"
        " (date_part('minute', %(expressions)s)::int / %(interval)s * %(interval)s)"
    )

    def __init__(self, expression, frequency=None, **extra):
        """
        :param expression: The field or expression to truncate.
        :param frequency: A `datetime.timedelta` object representing the interval.
                          Defaults to 15 minutes if not provided or invalid.
        :param extra: Any additional arguments to pass to Func.
        """
        # Default to 15 minutes if frequency is None or not a timedelta instance
        if frequency is None or not isinstance(frequency, timedelta):
            frequency = timedelta(minutes=15)

        # Extract interval in minutes from the timedelta
        interval = int(frequency.total_seconds() // 60)

        # Validate the interval
        if interval < 5 or interval % 5 != 0:
            raise ValueError(
                "Interval must be a multiple of 5 and greater than or equal to 5."
            )

        super().__init__(expression, interval=interval, **extra)


class Aggregates(object):
    _v_percentile_re = re.compile(r"v(\d{1,2})$")
    default_speed_intervals = {
        "10 km/h": (0, 10),
        "20 km/h": (11, 20),
        "30 km/h": (21, 30),
        "40 km/h": (31, 40),
        "50 km/h": (41, 50),
        "60 km/h": (51, 60),
        "70 km/h": (61, 70),
        "80 km/h": (71, 80),
        "90 km/h": (81, 90),
        "100 km/h": (91, 100),
        "110 km/h": (101, 110),
        ">110 km/h": (111, 255),
    }
    default_percentiles = [15, 50, 85]
    v_percentiles_name = "v_percentiles"
    v_intervals_name = "v_intervals"

    def __init__(
        self,
        *names: str,
        custom_speed_intervals: typing.Optional[AggregateIntervalsType] = None,
        percentiles: typing.Optional[typing.Sequence[int]] = None,
        vehicle_groups: typing.Optional[
            typing.Dict[MeasuringObjectVehicleClass, VehicleGroup]
        ] = None,
        filtered_vehicle_classes: typing.Optional[
            typing.Sequence[MeasuringObjectVehicleClass]
        ] = None,
    ):
        self._names = names
        self._speed_intervals = custom_speed_intervals
        if not self._speed_intervals:
            self._speed_intervals = self.default_speed_intervals
        self._percentiles = percentiles
        if self._percentiles is None:
            self._percentiles = self.default_percentiles
        self._vehicle_groups = vehicle_groups or {}
        self._filtered_vehicle_classes = filtered_vehicle_classes

    def _get_amount_aggregates_for_vehicle_class_enum_field(
        self, field: MeasuringObjectVehicleClassField
    ) -> typing.Dict[str, Count]:
        aggregates = {
            e.name: Coalesce(
                Sum(F("aggregated_amount"), filter=Q(**{field.name: e})), 0
            )
            for e in list(field.enum_class.all_without_groups)
            if e.name in self._filtered_vehicle_classes
        }
        aggregates.update(
            {
                vehicle_group_id: Sum(
                    F("aggregated_amount"),
                    filter=Q(**{f"{field.name}__in": vehicle_group.classes}),
                )
                for vehicle_group_id, vehicle_group in self._vehicle_groups.items()
                if vehicle_group.classes
            }
        )
        return aggregates

    def _get_amount_aggregates_for_enum_field(
        self, field: DjangoEnumField
    ) -> typing.Dict[str, Count]:
        return {
            e.name: Count("id", filter=Q(**{field.name: e}))
            for e in list(field.enum_class)
        }

    def get_sql_safe_aggregates(
        self,
        qs: typing.Union[MeasurementObjectQuerySet, ArgosMeasurementObjectQuerySet],
        sm_conversion_multiplier: int,
    ) -> typing.OrderedDict[str, Aggregate]:
        aggregates = collections.OrderedDict()
        for name in self._names:
            if name == "amount":
                aggregates[name] = Coalesce(Sum("aggregated_amount"), 0)
            elif name == "amount_vehicle_classes":
                aggregates.update(
                    self._get_amount_aggregates_for_vehicle_class_enum_field(
                        qs.vehicle_class_field
                    )
                )
            elif name == "amount_origins":
                aggregates.update(
                    self._get_amount_aggregates_for_enum_field(qs.origin_field)
                )
            elif name == "amount_destinations":
                aggregates.update(
                    self._get_amount_aggregates_for_enum_field(qs.destination_field)
                )
            elif name == "vavg":
                aggregates[name] = (
                    Sum(F("speed_weight"))
                    / Coalesce(Sum("aggregated_amount"), 1)
                    * sm_conversion_multiplier
                )
            elif name == "vmin":
                aggregates[name] = Min("vmin") * sm_conversion_multiplier
            elif name == "vmax":
                aggregates[name] = Max("vmax") * sm_conversion_multiplier
            elif name == self.v_percentiles_name:
                aggregates.update(
                    (
                        f"v{p}",
                        Percentile(F(f"v{p}") * sm_conversion_multiplier, p / 100.0),
                    )
                    for p in self._percentiles
                )
            elif name == self.v_intervals_name:
                aggregates.update(
                    {
                        p_name: Sum(
                            Case(
                                When(Q(speed__gte=p[0]) & Q(speed__lte=p[1]), then=1),
                                default=0,
                                output_field=IntegerField(),
                            )
                        )
                        for p_name, p in self._speed_intervals.items()
                    }
                )
            else:
                match_percentile = self._v_percentile_re.match(name)
                if match_percentile:
                    aggregates[name] = Percentile(
                        qs.speed_field.name, match_percentile.group(1)
                    )
                else:
                    raise KeyError("Unknown aggregate {}.".format(name))

        return collections.OrderedDict(
            {
                key.replace(" ", "__"): aggregate_function
                for key, aggregate_function in aggregates.items()
            }
        )

    def get_human_readable_aggregate_names(self, aggregates: collections.OrderedDict):
        return [key.replace("__", " ") for key in aggregates.keys()]

    def _get_function_aggregates_for_vehicle_class_enum_field(
        self, field: MeasuringObjectVehicleClassField
    ) -> typing.Dict[str, str]:
        functions = {
            e.name: "sum"
            for e in list(field.enum_class.all_without_groups)
            if e.name in self._filtered_vehicle_classes
        }
        functions.update(
            {
                vehicle_group_id.name: "sum"
                for vehicle_group_id, vehicle_group in self._vehicle_groups.items()
                if vehicle_group.classes
            }
        )
        return functions

    def _get_amount_functions_for_enum_field(
        self, field: DjangoEnumField
    ) -> typing.Dict[str, str]:
        return {e.name: "sum" for e in list(field.enum_class)}

    def get_aggregate_functions(
        self, qs: MeasurementObjectQuerySet
    ) -> typing.Dict[str, str]:
        functions = {}
        for name in self._names:
            if name == "amount":
                functions[name] = "sum"
            elif name == "amount_vehicle_classes":
                functions.update(
                    self._get_function_aggregates_for_vehicle_class_enum_field(
                        qs.vehicle_class_field
                    )
                )
            elif name == "amount_origins":
                functions.update(
                    self._get_amount_functions_for_enum_field(qs.origin_field)
                )
            elif name == "amount_destinations":
                functions.update(
                    self._get_amount_functions_for_enum_field(qs.destination_field)
                )
            elif name == "vavg":
                functions[name] = "mean"
            elif name == "vmin":
                functions[name] = "min"
            elif name == "vmax":
                functions[name] = "max"
            elif name == self.v_percentiles_name:
                functions.update((f"v{p}", "mean") for p in self._percentiles)
            elif name == self.v_intervals_name:
                functions.update({p_name: "sum" for p_name in self._speed_intervals})
            else:
                match_percentile = self._v_percentile_re.match(name)
                if match_percentile:
                    functions[name] = "mean"
                else:
                    raise KeyError("Unknown aggregate {}.".format(name))
        return functions


class MeasurementDataAnalysisQuerySet(object):
    def __init__(
        self,
        qs: MeasurementObjectQuerySet,
        speed_intervals: typing.Optional[AggregateIntervalsType] = None,
        percentiles: typing.Optional[typing.Sequence[int]] = None,
        speed_metric: typing.Optional[str] = None,
        vehicle_groups: typing.Optional[
            typing.Dict[MeasuringObjectVehicleClass, VehicleGroup]
        ] = None,
    ):
        self._qs = qs
        self._aggregate_speed_intervals = speed_intervals
        self._aggregate_percentiles = percentiles
        if self._aggregate_percentiles is None:
            self._aggregate_percentiles = Aggregates.default_percentiles
        self.speed_metric = speed_metric
        self.sm_conversion_multiplier = (
            0.621371 if self.speed_metric == "mph" else 1
        )  # sm_=> speed_metric_

        self.vehicle_groups = vehicle_groups or {}
        self._filtered_vehicle_groups_id = None
        self._filtered_vehicle_classes_wo_groups = (
            MeasuringObjectVehicleClass.all_without_groups
        )
        self._expanded_vehicle_classes = None

    @property
    def query_set(self):
        return self._qs

    def _clone(self, qs: QuerySet) -> MeasurementDataAnalysisQuerySet:
        clone = MeasurementDataAnalysisQuerySet(
            qs,
            self._aggregate_speed_intervals,
            self._aggregate_percentiles,
            self.speed_metric,
            self.vehicle_groups,
        )
        clone._filtered_vehicle_groups_id = self._filtered_vehicle_groups_id
        clone._filtered_vehicle_classes_wo_groups = (
            self._filtered_vehicle_classes_wo_groups
        )
        clone._expanded_vehicle_classes = self._expanded_vehicle_classes
        return clone

    def _to_df(
        self, qs: DataFrameQuerySet, fieldnames: typing.List[str], *args, **kwargs
    ) -> pd.DataFrame:
        # add stacked percentile annotation
        # qs.query.add_annotation(
        #     Percentile(
        #         F(qs.speed_field.name) * self.sm_conversion_multiplier,
        #         [
        #             qs.query.annotation_select[v_percentile].percentiles
        #             for v_percentile in v_percentiles
        #         ],
        #     ),
        #     Aggregates.v_percentiles_name,
        # )
        # fieldnames.append(Aggregates.v_percentiles_name)
        df = qs.to_dataframe(*fieldnames, *args, **kwargs)

        return df

    def _to_pivoted_df(
        self,
        qs: DataFrameQuerySet,
        index: typing.Optional[typing.Sequence[str]] = None,
        aggregates: typing.Optional[typing.Sequence[str]] = None,
        columns: typing.Optional[typing.Sequence[str]] = None,
        coerce_float: typing.Optional[bool] = None,
        margins: typing.Optional[bool] = None,
        margins_name: typing.Optional[str] = None,
        nan: typing.Optional[typing.Any] = np.nan,
        return_raw_df: typing.Optional[bool] = False,
        do_not_sort_cols: typing.Optional[bool] = False,
        frequency: typing.Optional[typing.Sequence[str]] = None,
    ) -> typing.Union[pd.DataFrame, pd.Series]:
        aggregates_obj = Aggregates(
            *(aggregates or ("amount",)),
            custom_speed_intervals=self._aggregate_speed_intervals,
            percentiles=self._aggregate_percentiles,
            vehicle_groups=self._get_vehicle_groups(),
            filtered_vehicle_classes=self._filtered_vehicle_classes_wo_groups,
        )
        qs = qs.annotate(sampled_time=TruncQuarterHour("sampled_time", frequency))
        aggregates = aggregates_obj.get_sql_safe_aggregates(
            qs, sm_conversion_multiplier=self.sm_conversion_multiplier
        )

        aggregate_names = aggregates_obj.get_human_readable_aggregate_names(aggregates)

        index = index or ()
        columns = columns or ()
        if isinstance(index, str):
            index = [index]
        if isinstance(columns, str):
            columns = [columns]
        fields = list(itertools.chain(index, columns))
        if not fields:
            series = pd.Series(qs.aggregate(**aggregates))
            series.rename(
                dict(zip(list(aggregates.keys()), aggregate_names)), inplace=True
            )
            return replace_df_nan(series, nan)
        qs = qs.values(*fields).order_by(*fields).annotate(**aggregates)
        df_fieldnames = list(itertools.chain(index, columns, list(aggregates)))
        df = self._to_df(qs, df_fieldnames, coerce_float=bool(coerce_float)).replace(
            [None, np.nan], nan
        )
        df.rename(
            columns=dict(zip(list(aggregates.keys()), aggregate_names)), inplace=True
        )

        # Special treatment when vehicle groups are provided / filtered by and
        # `vehicle_class` field is set as "GroupBy" field
        vehicle_groups = self._get_vehicle_groups()

        if (
            not df.empty
            and qs.vehicle_class_field.name in fields
            and self._filtered_vehicle_groups_id
        ):
            # Add total group
            vehicle_groups[MeasuringObjectVehicleClass.VEHICLE_GROUP_TOTAL] = (
                VehicleGroup("total", self._expanded_vehicle_classes)
            )
            vehicle_groups_df = [
                (df[df[qs.vehicle_class_field.name].isin(vehicle_group.classes)])
                .replace([None], nan)
                .groupby([col for col in fields if col != qs.vehicle_class_field.name])
                .agg(aggregates_obj.get_aggregate_functions(qs))
                .assign(vehicle_class=vehicle_group_id)
                .reset_index()
                for vehicle_group_id, vehicle_group in vehicle_groups.items()
            ]
            vcs = str([str(vc) for vc in self._filtered_vehicle_classes_wo_groups])
            df = pd.concat(
                [df.query(f"vehicle_class == {vcs}")] + vehicle_groups_df
            ).sort_index()

        if return_raw_df:
            return df
        if df.empty:
            # `DataFrame.pivot_table` not reshaping correctly when using an empty frame.
            # We do the reshaping manually.
            df = df.set_index(index)
            if columns:
                df = df.reindex(
                    pd.MultiIndex.from_product([[]] * len(columns), names=columns),
                    axis=1,
                )
            return df
        if do_not_sort_cols:
            return replace_df_nan(
                df.pivot_table(
                    values=(
                        aggregate_names[0]
                        if len(aggregate_names) == 1
                        else aggregate_names
                    ),
                    index=index,
                    columns=columns,
                    aggfunc=aggregates_obj.get_aggregate_functions(qs),
                    fill_value=0,
                    margins=margins and not df.empty,
                    margins_name=margins_name or "All",
                ).reindex(columns=aggregate_names, fill_value=0),
                nan,
            )
        return replace_df_nan(
            df.pivot_table(
                values=(
                    aggregate_names[0] if len(aggregate_names) == 1 else aggregate_names
                ),
                index=index,
                columns=columns,
                aggfunc=aggregates_obj.get_aggregate_functions(qs),
                fill_value=0,
                margins=bool(margins_name) and not df.empty,
                margins_name=margins_name or "All",
            ),
            nan,
        )

    def _filter_optional_ranges(
        self,
        lookup: str,
        *ranges: typing.Tuple[typing.Any, typing.Any],
        illegal_values: typing.Sequence[typing.Any] = None,
    ):
        if not ranges:
            return self

        if illegal_values is None:
            illegal_values = (None,)

        q_ranges = []
        for range in ranges:
            period_filter = {}
            if range[0] not in illegal_values:
                period_filter["{}__gte".format(lookup)] = range[0]
            if range[1] not in illegal_values:
                period_filter["{}__lte".format(lookup)] = range[1]
            q_ranges.append(Q(**period_filter))

        if not q_ranges:
            return self

        return self._clone(self._qs.filter(functools.reduce(operator.__or__, q_ranges)))

    def _get_vehicle_groups(
        self,
    ) -> typing.Dict[MeasuringObjectVehicleClass, VehicleGroup]:
        vehicle_group_ids = self._filtered_vehicle_groups_id
        if vehicle_group_ids is None:
            vehicle_group_ids = MeasuringObjectVehicleClass.groups_only
        return {
            vehicle_group_id: self.vehicle_groups[vehicle_group_id]
            for vehicle_group_id in vehicle_group_ids
            if vehicle_group_id in self.vehicle_groups
        }

    def filter_periods(self, *periods: PeriodType):
        return self._filter_optional_ranges(self._qs.timestamp_field.name, *periods)

    def filter_period(
        self,
        start_or_period: typing.Optional[StartDateOrPeriodType] = None,
        end: typing.Optional[datetime.datetime] = None,
    ) -> MeasurementDataAnalysisQuerySet:
        if start_or_period is None and end is None:
            return self
        if start_or_period is None or isinstance(start_or_period, datetime.datetime):
            start_or_period = (
                start_or_period,
                end,
            )
        return self.filter_periods(start_or_period)

    def filter_start_date(
        self, value: datetime.datetime
    ) -> MeasurementDataAnalysisQuerySet:
        return self.filter_period(value)

    def filter_end_date(
        self, value: datetime.datetime
    ) -> MeasurementDataAnalysisQuerySet:
        return self.filter_period(None, value)

    def filter_time_frames(self, *time_frames: TimeFrameType):
        return self._filter_optional_ranges(
            "{}__time".format(self._qs.timestamp_field.name),
            *time_frames,
            illegal_values=(
                None,
                datetime.time.min,
                datetime.time.max,
            ),
        )

    def filter_time_frame(
        self,
        start_or_time_frame: typing.Optional[StartTimeOrTimeFrameType] = None,
        end: typing.Optional[datetime.time] = None,
    ) -> MeasurementDataAnalysisQuerySet:
        if start_or_time_frame is None and end is None:
            return self
        if isinstance(start_or_time_frame, datetime.time):
            start_or_time_frame = (
                start_or_time_frame,
                end,
            )
        return self.filter_time_frames(start_or_time_frame)

    def filter_start_time(
        self, value: datetime.time
    ) -> MeasurementDataAnalysisQuerySet:
        return self.filter_time_frame(value)

    def filter_end_time(self, value: datetime.time) -> MeasurementDataAnalysisQuerySet:
        return self.filter_time_frame(None, value)

    def filter_day(self, day: datetime.date) -> MeasurementDataAnalysisQuerySet:
        return self._clone(
            self._qs.filter(**{"{}__date".format(self._qs.timestamp_field.name): day})
        )

    def filter_weekdays(
        self, weekdays: typing.Sequence[int]
    ) -> MeasurementDataAnalysisQuerySet:
        if weekdays is None:
            return self
        weekdays = frozenset(weekdays)
        all_weekdays = set(range(1, 8))
        assert not (
            weekdays - all_weekdays
        ), "Weekday can not be less than 1 and not be greater than 7."
        if len(weekdays) and len(weekdays) != len(all_weekdays):
            return self._clone(
                self._qs.filter(
                    **{
                        "{}__week_day__in".format(
                            self._qs.timestamp_field.name
                        ): weekdays
                    }
                )
            )
        return self

    def filter_vehicle_classes(
        self, vehicle_classes: typing.Sequence[MeasuringObjectVehicleClass]
    ) -> MeasurementDataAnalysisQuerySet:
        if vehicle_classes is None:
            return self

        vehicle_classes = set(vehicle_classes)
        # Extract vehicle groups. They need to be processed explicitly.
        possible_vehicle_groups = set(MeasuringObjectVehicleClass.groups_only)
        _filtered_vehicle_groups_id = frozenset(
            possible_vehicle_groups & vehicle_classes
        )

        _filtered_vehicle_classes_wo_groups = list(
            vehicle_classes - _filtered_vehicle_groups_id
        )

        _filtered_vehicle_groups_id = [
            vg_id
            for vg_id in _filtered_vehicle_groups_id
            if vg_id in self.vehicle_groups
        ]

        # Expand vehicle groups
        _expanded_vehicle_classes = frozenset(
            itertools.chain(
                _filtered_vehicle_classes_wo_groups,
                *[
                    self.vehicle_groups[vg].classes
                    for vg in _filtered_vehicle_groups_id
                ],
            )
        )

        if len(_expanded_vehicle_classes) and len(_expanded_vehicle_classes) != len(
            self._qs.vehicle_class_field.vehicle_classes
        ):
            clone = self._clone(
                self._qs.filter(
                    **{
                        "{}__in".format(
                            self._qs.vehicle_class_field.name
                        ): _expanded_vehicle_classes
                    }
                )
            )
            clone._filtered_vehicle_groups_id = _filtered_vehicle_groups_id
            clone._filtered_vehicle_classes_wo_groups = (
                _filtered_vehicle_classes_wo_groups
            )
            clone._expanded_vehicle_classes = _expanded_vehicle_classes
            return clone

        return self

    def odm(
        self,
        *aggregate_by: str,
        group_by: typing.Optional[typing.Sequence[str]] = None,
        pivot_by: typing.Optional[typing.Sequence[str]] = None,
        coerce_float: typing.Optional[bool] = None,
        margins: typing.Optional[bool] = None,
        margins_name: typing.Optional[str] = None,
        nan: typing.Optional[typing.Any] = np.nan,
    ) -> pd.DataFrame:
        """
        return aggregated DataFrame `Origin Destination Matrix`
        """
        if group_by is None:
            group_by = []
        elif isinstance(group_by, str):
            group_by = [group_by]
        else:
            group_by = list(group_by)

        return self._to_pivoted_df(
            qs=self._qs,
            index=[self._qs.origin_field.name, self._qs.destination_field.name]
            + group_by,
            aggregates=aggregate_by,
            columns=pivot_by,
            coerce_float=coerce_float,
            margins=margins,
            margins_name=margins_name,
            nan=nan,
        )

    def sampled(
        self,
        freq: TypeFreq,
        *aggregate_by: str,
        group_by: typing.Optional[typing.Sequence[str]] = None,
        freq_level: typing.Optional[int] = None,
        pivot_by: typing.Optional[typing.Sequence[str]] = None,
        coerce_float: typing.Optional[bool] = None,
        margins: typing.Optional[bool] = None,
        margins_name: typing.Optional[str] = None,
        nan: typing.Optional[typing.Any] = np.nan,
        return_raw_df: typing.Optional[bool] = False,
        do_not_sort_cols: typing.Optional[bool] = False,
    ) -> pd.DataFrame:
        """
        return aggregated DataFrame indexed by sampled time with
        optional columns to group by
        """
        if group_by is None:
            group_by = []
        elif isinstance(group_by, str):
            group_by = [group_by]
        else:
            group_by = list(group_by)

        if freq_level is None:
            freq_level = 0
        group_by.insert(freq_level, "sampled_time")
        return self._to_pivoted_df(
            qs=self._qs,
            frequency=freq,
            # qs=self._qs.sample(sampled_time=freq),
            index=group_by,
            aggregates=aggregate_by,
            columns=pivot_by,
            coerce_float=coerce_float,
            margins=margins,
            margins_name=margins_name,
            nan=nan,
            return_raw_df=return_raw_df,
            do_not_sort_cols=do_not_sort_cols,
        )

    def aggregated(
        self,
        *aggregate_by: str,
        group_by: typing.Optional[typing.Sequence[str]] = None,
        pivot_by: typing.Optional[typing.Sequence[str]] = None,
        coerce_float: typing.Optional[bool] = None,
        margins: typing.Optional[bool] = None,
        margins_name: typing.Optional[str] = None,
        nan: typing.Optional[typing.Any] = np.nan,
        return_raw_df: typing.Optional[bool] = False,
        do_not_sort_cols: typing.Optional[bool] = False,
    ) -> pd.DataFrame:
        """
        return aggregated DataFrame
        """
        return self._to_pivoted_df(
            qs=self._qs,
            index=group_by,
            aggregates=aggregate_by,
            columns=pivot_by,
            coerce_float=coerce_float,
            margins=margins,
            margins_name=margins_name,
            nan=nan,
            return_raw_df=return_raw_df,
            do_not_sort_cols=do_not_sort_cols,
        )

    def peak_hour_factor(
        self,
        day_times: typing.Optional[DayTimesType] = None,
        expand_with: typing.Optional[typing.Sequence[str]] = None,
        sub_totals: typing.Optional[typing.Union[bool, typing.Sequence[str]]] = None,
        sub_total_values: typing.Optional[
            typing.Union[
                typing.Any, typing.Sequence[typing.Any], typing.Dict[str, typing.Any]
            ]
        ] = None,
        nan: typing.Optional[typing.Any] = np.nan,
    ) -> pd.DataFrame:
        """
        return peak hour factors as DataFrame

        some definitions:
        -----------------------------------------------------------
        vph = hourly volume (volume per hour)
        vp15m = volume during the peak 15 minutes of the peak hour
        PHF = peak-hour factor = vph/(4 x vp15m)
        """
        # group_by = tuple(group_by) if group_by is not None else ()
        # partition_by = [F(field_name) for field_name in group_by]
        # index = ('leg', ) + group_by
        # order = index + ('-is_peak', )
        # fields = ('vph', 'vp15m', 'vph_amount', 'vp15m_amount', 'is_peak')

        v15m_sampled_df = (
            self._qs.annotate_day_times(leg=day_times)
            .sample(vp15m="15T")
            .annotate(
                vp15m_amount=Window(
                    expression=Sum("aggregated_amount"), partition_by=[F("vp15m")]
                ),
            )
            .order_by("vp15m")
            .distinct("vp15m")
            .to_dataframe("leg", "vp15m", "vp15m_amount", index="vp15m")
        )

        # Resample: Fill any missing 15m intervals
        start = v15m_sampled_df.index.min()
        end = v15m_sampled_df.index.max()
        if not pd.isnull(start) and not pd.isnull(end):
            v15m_sampled_df = v15m_sampled_df.reindex(
                pd.date_range(
                    start=v15m_sampled_df.index.min(),
                    end=v15m_sampled_df.index.max(),
                    freq="15T",
                    tz="UTC",
                )
            )
        v15m_sampled_df["vp15m_amount"] = v15m_sampled_df["vp15m_amount"].fillna(0)
        v15m_sampled_df["leg"] = v15m_sampled_df["leg"].fillna(method="ffill")
        v15m_sampled_df.index.name = "vp15m"

        # Calculate rolling 1-hour interval values + the max 15m interval value
        df = v15m_sampled_df.copy()
        df[["vph_amount", "vp15m_amount"]] = (
            df["vp15m_amount"]
            .iloc[::-1]
            .rolling(window="1H", min_periods=1)
            .agg(["sum", "max"])
            .iloc[::-1]
        )

        # Rename vp15m to vph since after applying the rolling amount, it
        # is the start time for the 1h interval.
        df = df.reset_index().rename(columns={"vp15m": "vph"})

        # Filter out only the daytime's highest 1h windows
        df = df.sort_values(by=["vph_amount", "vp15m_amount"], ascending=[False, False])
        df = df.groupby("leg").first()
        df.index.name = "leg"

        def find_matching_vp15m(row, original_df):
            """
            For a given row in df, find the first vp15m in original_df
            where:
                - vp15m_amount matches
                - vph is within [vp15m, vp15m + 45 minutes]
            """
            vph = row["vph"]
            vp15m_amount = row["vp15m_amount"]

            try:
                possible_matches = original_df.loc[vph : vph + pd.Timedelta(minutes=45)]
            except KeyError:
                return pd.NaT

            # Further filter where vp15m_amount matches
            matched = possible_matches[possible_matches["vp15m_amount"] == vp15m_amount]

            if not matched.empty:
                # Return the first occurrence (earliest vp15m)
                return matched.index[0]
            else:
                return pd.NaT

        vp15m = df.apply(lambda row: find_matching_vp15m(row, v15m_sampled_df), axis=1)
        df["vp15m"] = pd.Series() if vp15m.empty else vp15m

        if expand_with:
            index = ["leg"] + list(expand_with)
            group_by = ("vp15m",) + tuple(expand_with)
            leg_map = {
                row[1] + pd.Timedelta(minutes=15 * i): row[0]
                for row in df.reset_index().values.tolist()
                for i in range(4)
            }
            vp15m_filter = sorted(leg_map)

            # Get all 15m counts but filtered for each peak hour
            expanded_df = (
                self._qs.sample(vp15m="15T")
                .order_by(*group_by)
                .values(*group_by)
                .annotate(vp15m_amount=Sum("aggregated_amount"))
                .filter(vp15m__in=vp15m_filter)
                .to_dataframe(*group_by, "vp15m_amount")
            )
            expanded_df["leg"] = expanded_df["vp15m"].map(leg_map)
            expanded_df = expanded_df.set_index(["leg", "origin", "destination"])

            def get_vp15m_amount(s):
                df_filtered = expanded_df.loc[s.index.unique()]
                ts = df.loc[s.index.get_level_values("leg").unique()[0], "vp15m"]
                res_series = df_filtered[df_filtered["vp15m"] == ts]["vp15m_amount"]
                if res_series.empty:
                    return 0
                return res_series.values[0]

            # Get the 1h count and the max 15m value within the 1h
            min_vph = (
                expanded_df.groupby("leg")["vp15m"]
                .min()
                .reset_index()
                .rename(columns={"vp15m": "vph"})
            )
            aggregated = pd.merge(expanded_df.reset_index(), min_vph, on="leg")
            expanded_df = (
                aggregated.set_index(index)
                .groupby(level=["leg", "origin", "destination"])
                .agg(
                    vph=("vph", "min"),
                    vph_amount=("vp15m_amount", "sum"),
                    vp15m=(
                        "vp15m",
                        lambda s: df.loc[
                            s.index.get_level_values("leg").unique()[0], "vp15m"
                        ],
                    ),
                    vp15m_amount=(
                        "vp15m_amount",
                        get_vp15m_amount,
                    ),
                )
            )

            if sub_totals:
                if sub_totals is True:
                    sub_totals = expand_with
                if sub_total_values is None:
                    sub_total_values = "TOTAL"
                if not isinstance(sub_total_values, collections.abc.Mapping):
                    if isinstance(
                        sub_total_values, collections.abc.Sequence
                    ) and not isinstance(sub_total_values, str):
                        sub_total_values = dict(zip(sub_totals, sub_total_values))
                    else:
                        sub_total_values = dict.fromkeys(sub_totals, sub_total_values)

                expanded_df.reset_index(
                    inplace=True
                )  # workaround for https://github.com/pandas-dev/pandas/issues/21080

                def custom_sorter(labels):
                    return labels.map(lambda x: (0, x) if x == "TOTAL" else (1, x))

                expanded_df = pd.concat(
                    [
                        expanded_df.assign(
                            **{
                                expand_with_name: sub_total_values[expand_with_name]
                                for expand_with_name in sub_totals[i:]
                            }
                        )
                        .groupby(index)
                        .agg(
                            {
                                "vph_amount": "sum",
                                "vp15m_amount": "sum",
                                "vp15m": "max",
                                "vph": "max",
                            }
                        )
                        for i in range(0, len(expand_with) + 1)
                    ],
                    sort=False,
                ).sort_index(key=custom_sorter)

            df = expanded_df

        original_index_names = df.index.names
        df_reset = df.reset_index()
        df_reset["PHF"] = df_reset.vph_amount / (4 * df_reset.vp15m_amount)
        # Remove the PHF from all "expanded" rows since these rows represent the
        # 15-minute intervals of the total peak-hour.
        # The concrete expanded relation might have a different 15m peak interval.
        # Including PHF for expanded rows would yield incorrect values.
        # TODO: Consider revising the logic to use the actual 15-minute interval within
        #  the 1-hour period for the expanded values.
        #  This again would require adjusting the logic for generating sub-totals and
        #  totals, as upsampling is not feasible anymore.
        #  The total values have already been calculated at the beginning fo the
        #  function, but the sub-totals would need to be recalculated based
        #  on the subtotal relation and not by upsampling.
        df_reset.loc[df_reset.duplicated(subset="leg", keep="first"), "PHF"] = None
        df = df_reset.set_index(list(original_index_names) + ["vph"])
        # Convert vp15m_amount to int after summation, as it may contain NaN values,
        # causing it to be treated as float during aggregation.
        df["vp15m_amount"] = df["vp15m_amount"].astype(int)

        return replace_df_nan(df, nan)
