from __future__ import annotations

import string
import typing
from abc import ABC, abstractmethod
from collections import OrderedDict
from collections.abc import Generator, Iterable

import arrow
import pandas as pd
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from measuring.utils.datastructures import MeasuringObjectVehicleClass
from utils.export import CsvDataRowsExporter

if typing.TYPE_CHECKING:
    from measuring.data.models import ArgosMeasurementObject
    from measuring.models import AirGreenMeasurement, ArgosMeasurement, Measurement

CSV_EXPORTER_DEFAULT_CHUNK_SIZE = 10000


class MeasurementBaseCsvExporterFactory(ABC):
    DIALECT = "unix"
    _measurement: Measurement | ArgosMeasurement | AirGreenMeasurement

    def __init__(self, measurement):
        self._measurement = measurement

    @property
    def measurement(self):
        return self._measurement

    @abstractmethod
    def get_csv_exporter(
        self,
        vehicle_classes,
        chunk_size=CSV_EXPORTER_DEFAULT_CHUNK_SIZE,
        file_suffix=None,
        **csv_kwargs,
    ) -> CsvDataRowsExporter:
        """Should return `CsvDataRowsExporter`"""


class MeasurementPerRecordCsvExporterFactory(MeasurementBaseCsvExporterFactory):

    @property
    def header_row(self):
        return ["sampled_time", "origin", "destination", "class"]

    @property
    def header_row_with_speed(self):
        return ["sampled_time", "origin", "destination", "class", "speed"]

    def get_csv_exporter(
        self,
        vehicle_classes=None,
        chunk_size=CSV_EXPORTER_DEFAULT_CHUNK_SIZE,
        file_suffix=None,
        **csv_kwargs,
    ) -> CsvDataRowsExporter:
        aqs = self._measurement.analyze(additional_fields=["sampled_time"])
        if vehicle_classes:
            aqs = aqs.filter_vehicle_classes(vehicle_classes)
        data_iter: Iterable[ArgosMeasurementObject] = aqs.query_set.iterator(
            chunk_size=chunk_size
        )

        return CsvDataRowsExporter(
            (
                self._get_csv_data_gen_with_speed(data_iter)
                if self._measurement.data_is_speed_measured
                else self._get_csv_data_gen(data_iter, **csv_kwargs)
            ),
            dialect=self.DIALECT,
            file_suffix=file_suffix,
            **csv_kwargs,
        )

    def _get_csv_data_gen(
        self, data_iter: Iterable[ArgosMeasurementObject], **csv_kwargs
    ) -> Generator[list[str], None, None]:
        yield self.header_row
        for data in data_iter:
            yield self._get_csv_data_row(data)

    def _get_csv_data_gen_with_speed(
        self, data_iter: Iterable[ArgosMeasurementObject]
    ) -> Generator[list[str], None, None]:
        yield self.header_row_with_speed
        for data in data_iter:
            yield self._get_csv_data_row_with_speed(data)

    def _get_measurement_direction_names(
        self, data_object: ArgosMeasurementObject
    ) -> dict[str, str]:
        return self._measurement.get_direction_names_for_measured_obj(data_object)

    @abstractmethod
    def _get_csv_data_row(self, data_object: ArgosMeasurementObject) -> list[str]:
        pass

    @abstractmethod
    def _get_csv_data_row_with_speed(
        self, data_object: ArgosMeasurementObject
    ) -> list[str]:
        pass


class MeasurementUnixCsvExporterFactory(MeasurementPerRecordCsvExporterFactory):
    include_intermediate_stations: bool = False

    def __init__(self, measurement, include_intermediate_stations=False):
        super().__init__(measurement)

        self.include_intermediate_stations = include_intermediate_stations

    @property
    def header_row(self):
        base_row = super().header_row
        if self.include_intermediate_stations:
            base_row.append("intermediate_stations")
        return base_row

    @property
    def header_row_with_speed(self):
        base_row = super().header_row_with_speed
        if self.include_intermediate_stations:
            base_row.append("intermediate_stations")
        return base_row

    # noinspection PyMethodMayBeStatic
    def _format_datetime(self, dt):
        timestamp_string = dt.strftime("%Y-%m-%d %H:%M:%S.%f%z")
        timestamp_string = "{0}:{1}".format(
            timestamp_string[:-2], timestamp_string[-2:]
        )
        return timestamp_string

    def _get_intermediate_stations(
        self, data_object: ArgosMeasurementObject, direction_names: dict[str, str]
    ) -> typing.Optional[list[str]]:

        return (
            [
                direction_names[station_id]
                for station_id in data_object["pedestrian_stations"]
            ]
            if data_object["pedestrian_stations_ids"]
            else None
        )

    def _get_csv_data_row(self, data_object: ArgosMeasurementObject) -> list[str]:
        direction_names = self._get_measurement_direction_names(data_object)
        row_data = [
            self._format_datetime(timezone.localtime(data_object["sampled_time"])),
            direction_names[data_object["origin"]],
            direction_names[data_object["destination"]],
            data_object["vehicle_class"],
        ]
        if self.include_intermediate_stations:
            row_data.append(
                self._get_intermediate_stations(
                    data_object=data_object, direction_names=direction_names
                )
            )
        return row_data

    def _get_csv_data_row_with_speed(
        self, data_object: ArgosMeasurementObject
    ) -> list[str]:
        direction_names = self._get_measurement_direction_names(data_object)
        row_data = [
            self._format_datetime(timezone.localtime(data_object["sampled_time"])),
            direction_names[data_object["origin"]],
            direction_names[data_object["destination"]],
            data_object["vehicle_class"],
            data_object["speed"],
        ]
        if self.include_intermediate_stations:
            row_data.append(
                self._get_intermediate_stations(
                    data_object=data_object, direction_names=direction_names
                )
            )
        return row_data


class MeasurementUnixCsvWithMetaExporterFactory(MeasurementUnixCsvExporterFactory):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._direction_names = OrderedDict(
            sorted(
                self.measurement.direction_names.items(),
                key=lambda item: (len(item[1]) != 1, item[1]),
            )
        )
        self._pedestrian_polygon_names = OrderedDict(
            sorted(
                self.measurement.direction_names_pedestrians_cls.items(),
                key=lambda item: (
                    not item[1].startswith("P") or not item[1][1:].isdigit(),
                    item[1],
                ),
            )
        )

    def _get_measurement_direction_names(
        self, data_obj: ArgosMeasurementObject
    ) -> dict[str, str]:
        return (
            self._direction_names
            if data_obj["vehicle_class"] != MeasuringObjectVehicleClass.PEDESTRIAN
            else self._pedestrian_polygon_names
        )

    def _get_csv_meta_rows(self):
        def get_metadata_or_default(attribute, prefix, default="None"):
            _value = getattr(self.measurement, attribute, None)
            if _value and hasattr(_value, "isoformat"):
                _value = _value.isoformat()
            return f"{prefix}: {_value if _value else default}"

        metadata = [
            get_metadata_or_default("measurement_name", "#measurement_name"),
            get_metadata_or_default("instrument_type", "#instrument_type"),
            get_metadata_or_default(
                "data_set.measuring_instrument.serial", "#instrument_serial"
            ),
            get_metadata_or_default("data_start", "#measurement_start"),
            get_metadata_or_default("data_end", "#measurement_end"),
        ]

        used_keys = set()
        for direction, value in self._direction_names.items():
            if value in string.ascii_uppercase and value not in used_keys:
                new_key = value
            else:
                new_key = next(
                    letter
                    for letter in string.ascii_uppercase
                    if letter not in used_keys
                )
            used_keys.add(new_key)
            self._direction_names[direction] = new_key

        if self.measurement.direction_names_pedestrians_cls:
            used_keys = set()
            pending_directions = []

            # First pass: Assign existing valid polygon names
            for direction, value in list(self._pedestrian_polygon_names.items()):
                if value.lower().startswith("p") and value[1:].isdigit():
                    new_key = value.upper()
                    if new_key not in used_keys:
                        self._pedestrian_polygon_names[direction] = new_key
                        used_keys.add(new_key)
                    else:
                        pending_directions.append(direction)
                else:
                    pending_directions.append(direction)

            # Second pass: Assign new polygon names to the remaining directions
            p_counter = 1
            for direction in pending_directions:
                new_key = f"P{p_counter}"
                while new_key in used_keys:
                    p_counter += 1
                    new_key = f"P{p_counter}"
                self._pedestrian_polygon_names[direction] = new_key
                used_keys.add(new_key)

        formatted_direction_names_map = [
            f"#{mapped_value}: {self.measurement.direction_names[direction]}"
            for direction, mapped_value in sorted(
                self._direction_names.items(), key=lambda item: item[1]
            )
        ]

        formatted_pedestrian_polygons_map = [
            f"#{mapped_value}:"
            f" {self.measurement.direction_names_pedestrians_cls[direction]}"
            for direction, mapped_value in sorted(
                self._pedestrian_polygon_names.items(), key=lambda item: item[1]
            )
        ]

        metadata = (
            metadata[:5]
            + formatted_direction_names_map
            + formatted_pedestrian_polygons_map
            + metadata[5:]
        )

        return metadata

    def _get_csv_data_gen(self, data_iter, **csv_kwargs):
        for row in self._get_csv_meta_rows():
            yield [row]
        yield []
        yield from super()._get_csv_data_gen(data_iter, **csv_kwargs)

    def _get_csv_data_gen_with_speed(self, data_iter):
        for row in self._get_csv_meta_rows():
            yield [row]
        yield []
        yield from super()._get_csv_data_gen_with_speed(data_iter)


class MeasurementExcelCsvExporterFactory(MeasurementPerRecordCsvExporterFactory):
    DIALECT = "excel-tab"

    @property
    def header_row(self):
        return [_("Date"), _("Time"), _("Origin"), _("Destination"), _("Class")]

    @property
    def header_row_with_speed(self):
        return [
            _("Date"),
            _("Time"),
            _("Origin"),
            _("Destination"),
            _("Class"),
            _("Speed"),
        ]

    def _get_csv_data_row(self, data_object: ArgosMeasurementObject) -> list[str]:
        timestamp = timezone.localtime(data_object["sampled_time"])
        direction_names = self._get_measurement_direction_names(data_object)
        return [
            timestamp.strftime("%Y-%m-%d"),
            timestamp.strftime("%H:%M:%S"),
            direction_names[data_object["origin"]],
            direction_names[data_object["destination"]],
            data_object["vehicle_class"],
        ]

    def _get_csv_data_row_with_speed(
        self, data_object: ArgosMeasurementObject
    ) -> list[str]:
        timestamp = timezone.localtime(data_object["sampled_time"])
        direction_names = self._get_measurement_direction_names(data_object)
        return [
            timestamp.strftime("%Y-%m-%d"),
            timestamp.strftime("%H:%M:%S"),
            direction_names[data_object["origin"]],
            direction_names[data_object["destination"]],
            data_object["vehicle_class"],
            data_object["speed"],
        ]


class MeasurementLisaCsvExporterFactory(MeasurementBaseCsvExporterFactory):
    DIALECT = "excel"
    _DATE_FORMAT = "DD.MM.YYYY HH:mm"

    def __init__(
        self,
        measurement,
        available_vehicle_groups,
        interval_in_min=15,
        delimiter=";",
    ):
        super().__init__(measurement)
        self._interval_in_min = interval_in_min
        self._delimiter = delimiter
        self._site = measurement.measuring_site
        self._available_vehicle_groups = available_vehicle_groups
        self._directions_int_map = {
            k: i + 1 for i, k in enumerate(self._measurement.direction_names)
        }

        self._directions_int_map_ped = (
            {
                k: i + 1
                for i, k in enumerate(self._measurement.direction_names_pedestrians_cls)
            }
            if self._measurement.direction_names_pedestrians_cls
            else {}
        )

    def get_csv_exporter(
        self,
        vehicle_classes=None,
        chunk_size=CSV_EXPORTER_DEFAULT_CHUNK_SIZE,
        **csv_kwargs,
    ) -> CsvDataRowsExporter:
        vehicle_classes_wo_pedestrians = [
            MeasuringObjectVehicleClass[vc]
            for vc in (vehicle_classes or [])
            if vc not in {MeasuringObjectVehicleClass.PEDESTRIAN}
        ]
        df_wo_pedestrians = self._get_sampled_df(vehicle_classes_wo_pedestrians)

        return CsvDataRowsExporter(
            self._get_csv_data_gen(df_wo_pedestrians, vehicle_classes_wo_pedestrians),
            dialect=self.DIALECT,
            file_suffix="exp",
            delimiter=self._delimiter,
            **csv_kwargs,
        )

    def _format_datetime(self, dt):
        return arrow.get(timezone.localtime(dt)).format(self._DATE_FORMAT)

    def _get_sampled_df(self, vehicle_classes):
        return (
            self._measurement.analyze(vehicle_groups=self._available_vehicle_groups)
            .filter_vehicle_classes(vehicle_classes)
            .sampled(
                f"{self._interval_in_min}Min",
                "amount",
                "amount_vehicle_classes",
                group_by=("origin", "destination"),
            )
        )

    def _get_available_flows(self, df, directions_int_map):
        return [
            f"{directions_int_map[a]}->{directions_int_map[c]}"
            for a, c in df.index.droplevel().unique()
            if a in directions_int_map and c in directions_int_map
        ]

    def _get_csv_data_gen(self, df, vehicle_classes):
        start_str = "" if df.index.empty else self._format_datetime(df.index[0][0])
        end_str = (
            ""
            if df.index.empty
            else self._format_datetime(
                df.index[-1][0] + pd.Timedelta(minutes=self._interval_in_min)
            )
        )

        yield ["Lisa_Ascii_Zaehlexport_Version_2.0"]
        yield [f"Name der Zählung: {self._site}"]
        yield [f"Datumsformat: {self._DATE_FORMAT}"]
        yield [f"Von: {start_str}"]
        yield [f"Bis: {end_str}"]
        yield [f"Interval: {self._interval_in_min}"]
        yield [f"Kommentar: ID {self._measurement.id}"]
        yield [f"Arme: {len(self._directions_int_map)}"]
        directions = [
            f"{i}: {self._measurement.direction_names[direction]}"
            for direction, i in self._directions_int_map.items()
        ]
        for direction in directions:
            yield [direction]

        flows = self._get_available_flows(df, self._directions_int_map)

        # Workaround for CSV quoting the line:
        flow_idx_0 = flows.pop(0) if flows else None
        if flow_idx_0:
            flows.insert(0, f"Stroeme: {flow_idx_0}")
        yield flows

        yield ["Spurbezogen: Nein"]

        flows_header = [
            "VonArm",
            "NachArm",
            "Von",
            "Bis",
        ]
        # [col for col in df_wo_pedestrians.columns if col != 'amount']
        vehicle_classes_names = [
            (
                self._available_vehicle_groups[vehicle_class].name
                if vehicle_class in self._available_vehicle_groups
                else vehicle_class.name
            )
            for vehicle_class in vehicle_classes
        ]
        columns = vehicle_classes_names
        flows_header += columns
        yield flows_header
        yield from self._get_lisa_csv_data_rows(
            df, vehicle_classes, self._directions_int_map
        )

    def _get_lisa_csv_data_rows(
        self, df, vehicle_classes, directions_int_map, cross_flows_map=None
    ):
        for index, row in df.iterrows():
            time, origin, destination = index
            formatted_values = [
                "" if row.get(vc, 0) == 0 else str(row.get(vc, 0))
                for vc in vehicle_classes
            ]
            row = [
                directions_int_map[origin],
                directions_int_map[destination],
                self._format_datetime(time),
                self._format_datetime(
                    time + pd.Timedelta(minutes=self._interval_in_min)
                ),
            ] + formatted_values
            if cross_flows_map:
                row = [cross_flows_map[origin, destination]] + row
            yield row

    def _get_csv_data_row(self, data):
        pass

    def _get_csv_data_row_with_speed(self, data):
        pass
