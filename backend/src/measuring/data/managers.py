# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import datetime
import functools
import json
import operator
import typing

import numpy as np
import pandas as pd
from django.apps import apps
from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import FieldDoesNotExist
from django.core.serializers.json import DjangoJSONEncoder
from django.db import connection
from django.db.models import (
    Case,
    DateTimeField,
    F,
    IntegerField,
    Manager,
    Q,
    Value,
    When,
)
from django.db.models.functions import Coalesce
from django.forms.models import model_to_dict
from django.utils.dateparse import parse_datetime
from timescale.db.models.expressions import TimeBucket
from timescale.db.models.querysets import TimescaleQuerySet

from measuring.model_fields import (
    MeasuringObjectDirectionsField,
    MeasuringObjectVehicleClassField,
)
from measuring.utils.datastructures import (
    MeasuringObjectMultiDirection,
    MeasuringObjectVehicleClass,
)
from utils.django.fields import DjangoEnumField, DjangoEnumFieldEnum
from utils.django.sql.functions import TypeFreq, freq_to_time_interval
from utils.django.sql.postgres.functions import ArrayAt, ArrayTransform, CustomF
from utils.queryset import DataFrameQuerySet

__all__ = [
    "MeasurementObjectQuerySet",
    "ArgosMeasurementObjectQuerySet",
    "DayTimes",
    "DayTimesType",
    "DayTimeIntervals",
    "ArgosMeasurementObjectManager",
]


class DayTimes(DjangoEnumFieldEnum):
    MORNING = "morning"
    AFTERNOON = "afternoon"
    EVENING = "evening"
    NIGHT = "night"
    OTHER = "other"


DayTimesIntervalType = typing.Tuple[datetime.time, datetime.time]
DayTimesType = typing.Dict[DayTimes, DayTimesIntervalType]
StrDayTimesType = typing.Dict[str, DayTimesIntervalType]


class DayTimeIntervals(dict):
    DEFAULT_DAY_TIMES: DayTimesType = {
        DayTimes.MORNING: (datetime.time(5), datetime.time(12)),
        DayTimes.AFTERNOON: (datetime.time(12), datetime.time(17)),
        DayTimes.EVENING: (datetime.time(17), datetime.time(21)),
        DayTimes.NIGHT: (datetime.time(21), datetime.time(5)),
    }

    def __init__(
        self,
        day_times: typing.Optional[typing.Union[StrDayTimesType, DayTimesType]] = None,
    ):
        super().__init__()
        day_times = day_times or self.DEFAULT_DAY_TIMES
        for day_time, interval in day_times.items():
            if interval[0] > interval[1]:
                self[DayTimes(day_time)] = (
                    (
                        interval[0],
                        datetime.time.max,
                    ),
                    (
                        datetime.time.min,
                        interval[1],
                    ),
                )
            else:
                self[DayTimes(day_time)] = (interval,)

    def is_overlapped(self):
        sorted_intervals = sorted(
            [item for sublist in self.values() for item in sublist],
            key=lambda element: (element[0]),
        )
        for interval, next_interval in zip(sorted_intervals, sorted_intervals[1:]):
            if interval[1] > next_interval[0]:
                return False
        return True


class DayTimesField(DjangoEnumField):
    enum_class = DayTimes


class MeasurementObjectQuerySet(DataFrameQuerySet, TimescaleQuerySet):
    """ """

    @property
    def timestamp_field(self) -> DateTimeField:
        return self.model._meta.get_field("timestamp")

    @property
    def vehicle_class_field(self) -> MeasuringObjectVehicleClassField:
        return self.model._meta.get_field("vehicle_class")

    @property
    def origin_field(self) -> MeasuringObjectDirectionsField:
        try:
            return self.query.annotations["origin"].output_field
        except KeyError:
            raise FieldDoesNotExist(
                "`origin` is missing from annotations. Make sure to always use"
                f" `{self.__class__.__name__}` from"
                f" `{ArgosMeasurementObjectManager.__class__.__name__}`."
            )

    @property
    def destination_field(self) -> MeasuringObjectDirectionsField:
        try:
            return self.query.annotations["destination"].output_field
        except KeyError:
            raise FieldDoesNotExist(
                "`destination` is missing from annotations. Make sure to always use"
                f" `{self.__class__.__name__}` from"
                f" `{ArgosMeasurementObjectManager.__class__.__name__}`."
            )

    @property
    def speed_field(self) -> IntegerField:
        return self.model._meta.get_field("speed")

    @property
    def qualifier_field(self) -> IntegerField:
        return self.model._meta.get_field("qualifier")

    def annotate(self, *args, **kwargs) -> MeasurementObjectQuerySet:
        # noinspection PyTypeChecker
        return super().annotate(*args, **kwargs)

    def sample(self, **frequencies: TypeFreq) -> MeasurementObjectQuerySet:
        return self.annotate(
            **{
                field_name: TimeBucket(
                    self.timestamp_field.name, freq_to_time_interval(freq)
                )
                for field_name, freq in frequencies.items()
            }
        )

    def values(self, *args, **kwargs):
        # Default fields to include if no args are provided
        default_fields = [
            "object_id",
            "timestamp",
            "data_set",
            "vehicle_class",
            "origin_id",
            "destination_id",
            "speed",
            "qualifier",
            "pedestrian_stations_ids",
        ]

        # If args are provided, use them instead of the default fields
        if args:
            selected_fields = list(args)
        else:
            selected_fields = default_fields

        # Handle 'additional_fields' logic
        additional_fields = kwargs.get("additional_fields", [])
        selected_fields += additional_fields  # Add additional fields to selected fields

        # Handle 'exclude' logic
        exclude = kwargs.get("exclude", [])
        if exclude:
            # Remove any fields listed in 'exclude' from the selected fields
            selected_fields = [
                field for field in selected_fields if field not in exclude
            ]

        kwargs.pop("exclude", None)
        kwargs.pop("additional_fields", None)

        return super().values(*selected_fields, **kwargs).reverse()

    def annotate_day_times(
        self, **day_times_fields: DayTimesType
    ) -> MeasurementObjectQuerySet:
        day_times_fields = {
            day_times_field_name: DayTimeIntervals(day_times)
            for day_times_field_name, day_times in day_times_fields.items()
        }
        # assert all(
        #     [day_times.is_overlapped() for day_times in day_times_fields.values()]
        # ), "day_times intervals overlap"

        output_field = DayTimesField()
        return self.annotate(
            **{
                field_name: Case(
                    *[
                        When(
                            functools.reduce(
                                operator.__or__,
                                [
                                    Q(
                                        **{
                                            "{}__time__range".format(
                                                self.timestamp_field.name
                                            ): tuple(interval)
                                        }
                                    )
                                    for interval in day_times[day_time]
                                ],
                            ),
                            then=Value(day_time, output_field=output_field),
                        )
                        for day_time in day_times
                    ],
                    default=Value(DayTimes.OTHER, output_field=output_field),
                    output_field=output_field,
                )
                for field_name, day_times in day_times_fields.items()
            }
        )


class ArgosMeasurementObjectQuerySet(MeasurementObjectQuerySet):
    """
    Queryset for `ArgosMeasurementObject` instances
    """

    def bulk_create(self, objs, **kwargs):
        results = super().bulk_create(objs, **kwargs)
        return results

    def bulk_create_from_data(self, data, data_set, default_qualifier=1.0, **kwargs):
        # batch size default
        kwargs.setdefault("batch_size", 5000)
        kwargs.setdefault("ignore_conflicts", True)

        # create the measurement data
        self.bulk_create(
            [
                self.model(
                    timestamp=row["timestamp"],
                    origin_id=(
                        data_set.directions.index(row["origin"]) + 1
                        if "origin" in row
                        else row["origin_id"]
                    ),
                    destination_id=(
                        data_set.directions.index(row["destination"]) + 1
                        if "destination" in row
                        else row["destination_id"]
                    ),
                    vehicle_class=MeasuringObjectVehicleClass(row["vehicle_class"]),
                    speed=row["speed"],
                    qualifier=row.get("qualifier", default_qualifier),
                    data_set=data_set,
                    object_id=row["object_id"],
                )
                for row in data
            ],
            **kwargs,
        )

    def update(self, **kwargs):
        """
        Custom update method to update fields in all records returned by self.values().
        Fields to update are passed via kwargs.
        """
        if not kwargs:
            raise ValueError("No fields to update were provided.")

        queryset_values = self.values()

        fields = ", ".join([f"{field} = %s" for field in kwargs.keys()])
        values_to_set = list(kwargs.values())

        for record in queryset_values:
            data_set_id = record["data_set"]
            sql_query = (
                f"UPDATE data_argosmeasurementobject SET {fields} WHERE data_set_id"
                " = %s"
            )
            values = values_to_set + [data_set_id]

            with connection.cursor() as cursor:
                cursor.execute(sql_query, values)

    def values_to_json(self):
        return json.dumps(
            list(
                self.values(
                    "timestamp",
                    "origin",
                    "destination",
                    "vehicle_class",
                    "speed",
                    "qualifier",
                )
            ),
            cls=DjangoJSONEncoder,
        )

    @staticmethod
    def values_from_json(json_str):
        loaded_objs = []
        for obj in json.loads(json_str):
            loaded_objs.append(
                {
                    "timestamp": parse_datetime(obj["timestamp"]),
                    "vehicle_class": MeasuringObjectVehicleClass(obj["vehicle_class"]),
                    "speed": obj["speed"],
                    "qualifier": obj["qualifier"],
                    "origin": MeasuringObjectMultiDirection(obj["origin"]),
                    "destination": MeasuringObjectMultiDirection(obj["destination"]),
                }
            )
        return loaded_objs


class ArgosMeasurementObjectManager(
    Manager.from_queryset(ArgosMeasurementObjectQuerySet)
):
    def create(self, **kwargs):
        measurement_objs = self.bulk_create(
            [self.model(pk=None, **kwargs)],
            batch_size=1,
            ignore_conflicts=True,
        )
        return measurement_objs[0]

    def delete_by_data_set(self, data_set_id):
        """
        Deletes all ArgosMeasurementObject records related to the given
        data_set_id using raw SQL.
        """
        with connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM data_argosmeasurementobject WHERE data_set_id = %s",
                [data_set_id],
            )

    def _map_qs_directions(self, qs):
        origin_field = MeasuringObjectDirectionsField(name="origin")
        origin_field.model = self.model

        dest_field = MeasuringObjectDirectionsField(name="destination")
        dest_field.model = self.model

        return qs.annotate(
            origin=ArrayAt(
                Case(
                    When(
                        vehicle_class=MeasuringObjectVehicleClass.PEDESTRIAN,
                        then=F("data_set__directions_pedestrians_cls"),
                    ),
                    When(
                        ~Q(vehicle_class=MeasuringObjectVehicleClass.PEDESTRIAN),
                        then=F("data_set__directions"),
                    ),
                    default=F("data_set__directions"),
                ),
                F("origin_id"),
                output_field=origin_field,
            ),
            destination=ArrayAt(
                Case(
                    When(
                        vehicle_class=MeasuringObjectVehicleClass.PEDESTRIAN,
                        then=F("data_set__directions_pedestrians_cls"),
                    ),
                    When(
                        ~Q(vehicle_class=MeasuringObjectVehicleClass.PEDESTRIAN),
                        then=F("data_set__directions"),
                    ),
                    default=F("data_set__directions"),
                ),
                F("destination_id"),
                output_field=dest_field,
            ),
        )

    def get_queryset(self):
        qs = super().get_queryset()
        qs = self._map_qs_directions(qs)
        qs = qs.filter(
            timestamp__gte=Coalesce(F("data_set__data_start"), Value("-infinity")),
            timestamp__lte=Coalesce(F("data_set__data_end"), Value("+infinity")),
        )
        return qs


class AggArgosMeasurementQuerySet(DataFrameQuerySet, TimescaleQuerySet):
    """
    QuerySet for the materialized view 'argos_measurement_object_daily_summary'.
    This QuerySet is intended to support read-only operations such as querying,
    filtering, and aggregations on the materialized view.
    """

    @property
    def timestamp_field(self) -> DateTimeField:
        return self.model._meta.get_field("sampled_time")

    @property
    def speed_field(self) -> IntegerField:
        return self.model._meta.get_field("speed")

    @property
    def vehicle_class_field(self) -> MeasuringObjectVehicleClassField:
        return self.model._meta.get_field("vehicle_class")

    @property
    def origin_field(self) -> MeasuringObjectDirectionsField:
        try:
            return self.query.annotations["origin"].output_field
        except KeyError:
            raise FieldDoesNotExist(
                "`origin` is missing from annotations. Make sure to always use"
                f" `{self.__class__.__name__}` from"
                f" `{ArgosMeasurementObjectManager.__class__.__name__}`."
            )

    @property
    def destination_field(self) -> MeasuringObjectDirectionsField:
        try:
            return self.query.annotations["destination"].output_field
        except KeyError:
            raise FieldDoesNotExist(
                "`destination` is missing from annotations. Make sure to always use"
                f" `{self.__class__.__name__}` from"
                f" `{ArgosMeasurementObjectManager.__class__.__name__}`."
            )

    def annotate_day_times(
        self, **day_times_fields: DayTimesType
    ) -> MeasurementObjectQuerySet:
        day_times_fields = {
            day_times_field_name: DayTimeIntervals(day_times)
            for day_times_field_name, day_times in day_times_fields.items()
        }
        # assert all([day_times.is_overlapped()
        # for day_times in day_times_fields.values()]), \
        #     'day_times intervals overlap'

        output_field = DayTimesField()
        return self.annotate(
            **{
                field_name: Case(
                    *[
                        When(
                            functools.reduce(
                                operator.__or__,
                                [
                                    Q(
                                        **{
                                            "{}__time__gte".format(
                                                self.timestamp_field.name
                                            ): interval[0],
                                            "{}__time__lt".format(
                                                self.timestamp_field.name
                                            ): interval[1],
                                        }
                                    )
                                    for interval in day_times[day_time]
                                ],
                            ),
                            then=Value(day_time, output_field=output_field),
                        )
                        for day_time in day_times
                    ],
                    default=Value(DayTimes.OTHER, output_field=output_field),
                    output_field=output_field,
                )
                for field_name, day_times in day_times_fields.items()
            }
        )

    def annotate(self, *args, **kwargs) -> AggArgosMeasurementQuerySet:
        # noinspection PyTypeChecker
        return super().annotate(*args, **kwargs)

    def sample(self, **frequencies: TypeFreq) -> AggArgosMeasurementQuerySet:
        return self.annotate(
            **{
                field_name: TimeBucket(
                    self.timestamp_field.name, freq_to_time_interval(freq)
                )
                for field_name, freq in frequencies.items()
            }
        )

    def values(self, *args, **kwargs):
        """
        Retrieves the selected fields from the materialized view with optional
        additional fields and exclusion functionality.
        """
        default_fields = [
            "origin",
            "origin_id",
            "destination_id",
            "destination",
            "vehicle_class",
            "data_set",
            "speed",
            "vmin",
            "vmax",
            "v85",
            "v50",
            "v15",
            "pedestrian_stations_ids",
        ]

        # Handle selected fields
        selected_fields = list(args) if args else default_fields

        # Handle additional fields
        additional_fields = kwargs.pop("additional_fields", [])
        if additional_fields:
            selected_fields += additional_fields

        # Handle excluded fields
        exclude = kwargs.pop("exclude", [])
        if exclude:
            selected_fields = [
                field for field in selected_fields if field not in exclude
            ]

        return super().values(*selected_fields, **kwargs)

    @staticmethod
    def values_from_json(json_str):
        # Load the JSON data into a Python list
        data = [
            {
                "timestamp": parse_datetime(obj["timestamp"]),
                "vehicle_class": obj["vehicle_class"],
                "speed": obj["speed"],
                "qualifier": obj["qualifier"],
                "origin": obj["origin"],
                "destination": obj["destination"],
            }
            for obj in json.loads(json_str)
        ]

        # Convert data to a DataFrame
        df = pd.DataFrame(data)
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        df["sampled_time"] = df["timestamp"].dt.floor("5T")
        # Perform aggregation
        aggregated_df = (
            df.groupby(["sampled_time", "vehicle_class", "origin", "destination"])
            .agg(
                aggregated_amount=("speed", "count"),
                speed_weight=("speed", "sum"),
                speed=("speed", "mean"),
            )
            .reset_index()
        )

        selected_columns = aggregated_df[
            ["sampled_time", "vehicle_class", "origin", "destination", "speed"]
        ]

        result = [
            {
                "sampled_time": item["sampled_time"].to_pydatetime(),
                "vehicle_class": MeasuringObjectVehicleClass[item["vehicle_class"]],
                "origin": MeasuringObjectMultiDirection[item["origin"]],
                "destination": MeasuringObjectMultiDirection[item["destination"]],
                "speed": item["speed"],
            }
            for item in selected_columns.to_dict(orient="records")
        ]

        return result


class AggArgosMeasurementManager(Manager.from_queryset(AggArgosMeasurementQuerySet)):
    """
    Manager for 'argos_measurement_object_daily_summary' model.
    This manager extends Django's base Manager and uses the custom QuerySet
    'AggArgosMeasurementQuerySet' to interact with the materialized view.
    """

    def create(self, **kwargs):
        measurement_objs = self.bulk_create(
            [self.model(pk=None, **kwargs)],
            batch_size=1,
            ignore_conflicts=True,
        )
        return measurement_objs[0]

    def delete_by_data_set(self, data_set_id):
        """
        Deletes all ArgosMeasurementObject records related to the given
        data_set_id using raw SQL.
        """
        with connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM agg_data_for_terminated_uploads WHERE data_set_id = %s",
                [data_set_id],
            )

    def bulk_create(self, objs, **kwargs):
        agg_data_model = apps.get_model("data", "AggDataForTerminatedUploads")
        if not isinstance(objs[0], agg_data_model):
            dicts = [model_to_dict(obj, exclude=["id"]) for obj in objs]
            df = pd.DataFrame(dicts)
            df["timestamp"] = pd.to_datetime(df["timestamp"])
            df["sampled_time"] = df["timestamp"].dt.floor("5T")
            df["speed"] = df["speed"].fillna(0)
            df["pedestrian_stations_ids"] = df["pedestrian_stations_ids"].fillna("None")
            df = (
                df.groupby(
                    [
                        "sampled_time",
                        "data_set",
                        "origin_id",
                        "destination_id",
                        "vehicle_class",
                        "pedestrian_stations_ids",
                    ],
                    dropna=False,
                )
                .agg(
                    aggregated_amount=("speed", "count"),
                    speed_weight=("speed", "sum"),
                    speed=("speed", "mean"),
                    vmin=("speed", "min"),
                    vmax=("speed", "max"),
                    v95=("speed", lambda x: np.percentile(x, 95)),
                    v85=("speed", lambda x: np.percentile(x, 85)),
                    v50=("speed", lambda x: np.percentile(x, 50)),
                    v15=("speed", lambda x: np.percentile(x, 15)),
                    v5=("speed", lambda x: np.percentile(x, 5)),
                )
                .reset_index()
            )
            df["pedestrian_stations_ids"] = df["pedestrian_stations_ids"].replace(
                "None", None
            )

            argos_data_set = apps.get_model("measuring", "ArgosMeasurementDataSet")
            objs = [
                self.model(
                    data_set=argos_data_set.objects.get(id=row["data_set"]),
                    data_set_id=row["data_set"],
                    sampled_time=row["sampled_time"].to_pydatetime(),
                    vehicle_class=row["vehicle_class"],
                    origin_id=row["origin_id"],
                    destination_id=row["destination_id"],
                    aggregated_amount=row["aggregated_amount"],
                    pedestrian_stations_ids=None,
                    speed_weight=row["speed_weight"],
                    speed=row["speed"],
                    vmin=row["vmin"],
                    vmax=row["vmax"],
                    v95=row["v95"],
                    v85=row["v85"],
                    v50=row["v50"],
                    v15=row["v15"],
                    v5=row["v5"],
                )
                for _, row in df.iterrows()
            ]

        results = super().bulk_create(objs, **kwargs)
        return results

    def bulk_create_from_data(self, data, data_set, default_qualifier=1.0, **kwargs):
        # batch size default
        kwargs.setdefault("batch_size", 5000)
        kwargs.setdefault("ignore_conflicts", True)

        argos_measurement_objs = apps.get_model("data", "ArgosMeasurementObject")
        # create the measurement data
        self.bulk_create(
            [
                argos_measurement_objs(
                    timestamp=row["timestamp"],
                    origin_id=(
                        data_set.directions.index(row["origin"]) + 1
                        if "origin" in row
                        else row["origin_id"]
                    ),
                    destination_id=(
                        data_set.directions.index(row["destination"]) + 1
                        if "destination" in row
                        else row["destination_id"]
                    ),
                    vehicle_class=MeasuringObjectVehicleClass(row["vehicle_class"]),
                    speed=row["speed"],
                    qualifier=row.get("qualifier", default_qualifier),
                    data_set=data_set,
                    object_id=row["object_id"],
                )
                for row in data
            ],
            **kwargs,
        )

    def _map_qs_directions(self, qs):
        origin_field = MeasuringObjectDirectionsField(name="origin")
        origin_field.model = self.model

        dest_field = MeasuringObjectDirectionsField(name="destination")
        dest_field.model = self.model

        pedestrian_stations_field = ArrayField(
            base_field=MeasuringObjectDirectionsField(), name="pedestrian_stations"
        )
        pedestrian_stations_field.model = self.model

        return (
            super()
            .get_queryset()
            .annotate(
                origin=ArrayAt(
                    Case(
                        When(
                            vehicle_class=MeasuringObjectVehicleClass.PEDESTRIAN,
                            then=F("data_set__directions_pedestrians_cls"),
                        ),
                        When(
                            ~Q(vehicle_class=MeasuringObjectVehicleClass.PEDESTRIAN),
                            then=F("data_set__directions"),
                        ),
                        default=F("data_set__directions"),
                    ),
                    F("origin_id"),
                    output_field=origin_field,
                ),
                destination=ArrayAt(
                    Case(
                        When(
                            vehicle_class=MeasuringObjectVehicleClass.PEDESTRIAN,
                            then=F("data_set__directions_pedestrians_cls"),
                        ),
                        When(
                            ~Q(vehicle_class=MeasuringObjectVehicleClass.PEDESTRIAN),
                            then=F("data_set__directions"),
                        ),
                        default=F("data_set__directions"),
                    ),
                    F("destination_id"),
                    output_field=dest_field,
                ),
                pedestrian_stations=ArrayTransform(
                    ArrayAt(
                        Case(
                            When(
                                vehicle_class=MeasuringObjectVehicleClass.PEDESTRIAN,
                                then=F("data_set__directions_pedestrians_cls"),
                            ),
                            When(
                                ~Q(
                                    vehicle_class=MeasuringObjectVehicleClass.PEDESTRIAN
                                ),
                                then=F("data_set__directions"),
                            ),
                            default=F("data_set__directions"),
                        ),
                        index_expression=CustomF("unnest"),
                        output_field=None,
                    ),
                    F("pedestrian_stations_ids"),
                    output_field=pedestrian_stations_field,
                ),
            )
        )

    def get_queryset(self):
        qs = super().get_queryset()
        qs = self._map_qs_directions(qs)
        return qs


class ArgosAnalysisTrackObjectQuerySet(DataFrameQuerySet, TimescaleQuerySet):
    """ """

    def values(self, *args, **kwargs):
        # Default fields to include if no args are provided
        default_fields = [
            "track_id",
            "event_sequence",
            "start_timestamp",
            "end_timestamp",
            "vehicle_class",
            "track_data",
            "data_set",
        ]

        # If args are provided, use them instead of the default fields
        if args:
            selected_fields = list(args)
        else:
            selected_fields = default_fields

        # Handle 'additional_fields' logic
        additional_fields = kwargs.get("additional_fields", [])
        selected_fields += additional_fields  # Add additional fields to selected fields

        # Handle 'exclude' logic
        exclude = kwargs.get("exclude", [])
        if exclude:
            # Remove any fields listed in 'exclude' from the selected fields
            selected_fields = [
                field for field in selected_fields if field not in exclude
            ]

        kwargs.pop("exclude", None)
        kwargs.pop("additional_fields", None)

        return super().values(*selected_fields, **kwargs).reverse()


class ArgosAnalysisTrackObjectManager(
    Manager.from_queryset(ArgosAnalysisTrackObjectQuerySet)
):
    def get_queryset(self):
        return super().get_queryset()
