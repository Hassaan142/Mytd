# -*- coding: utf-8 -*-
""" """
from __future__ import annotations

import copy
import csv
import datetime
import io
import json
import logging
import secrets
import string
import typing
import zipfile
from dataclasses import asdict
from enum import Enum, IntEnum
from xml.dom import minidom
from xml.etree import ElementTree

import dateutil
import dateutil.parser
import numpy as np
import pytz
import track_counting
import zipstream
from dict2xml import dict2xml
from django.conf import settings
from django.utils.encoding import smart_str as smart_text
from django.utils.timezone import is_naive, make_aware
from packaging import version
from pydantic import ConfigDict, Extra
from pydantic.dataclasses import dataclass
from track_counting import geometry as track_counting_geometry
from track_counting.component.counting_line import CountingLine
from track_counting.component.counting_status import CountingStatus
from track_counting.component.distance_data import DistanceData
from track_counting.component.protobuf.events_pb2 import AnalysisStartEvent
from track_counting.component.protobuf.events_pb2 import DistanceData as Pb2DistanceData
from track_counting.component.protobuf.events_pb2 import Line as Pb2Line
from track_counting.component.protobuf.events_pb2 import Polygon as Pb2Polygon
from track_counting.component.serializers.proto_serializer import ProtoSerializer
from track_counting.geometry import Point, Polygon
from track_counting.loaders.config_file_loader import ConfigFileLoader
from track_counting.loaders.config_loader import StartEventConfigLoader
from track_counting.loaders.protobuf_loader import ProtobufLoader
from track_counting.settings import (
    COUNTRY_CODE_GERMANY,
    COUNTRY_CODE_USA,
    DEFAULT_CAMERA_ELEVATION,
    DEFAULT_CAMERA_PITCH_ANGLE,
    DEFAULT_CAMERA_ROLL,
    DEFAULT_CAMERA_VERTICAL_FOV,
    DEFAULT_FPS,
)
from track_counting.track import Track
from track_counting.track_counting import compute_tracks, generate_data_block

from measuring.importing.base import ParserError
from measuring.utils.argos.encryption import (
    ArgosDecryptException,
    ArgosInvalidHeadersException,
    ArgosSignatureException,
    decrypt_data_from_device,
)
from utils.general import batch_copy_data
from utils.io import fp_to_iterable
from utils.zip import FunZipException, funzip

__all__ = [
    "ArgosVehicleClasses",
    "ArgosMeasurementFileParser",
    "ArgosDataFileParser",
    "ArgosXmlConfigurationFileParser",
    "ArgosEnvelope",
    "ArgosMeasurementFile",
    "ArgosNoDataFileException",
    "ArgosDrawnLine",
    "ArgosPortLine",
    "ArgosDistanceLine",
    "ArgosDistance",
    "ArgosPortLineValidationError",
    "ArgosMissingFileException",
    "ArgosDataUtils",
    "ArgosDataProcessorException",
    "ArgosTrackingResultProcessor",
    "ARGOS_VEHICLE_CLASSES_NAMES",
    "ArgosTrackCountingConfig",
    "ArgosPolygon",
    "ArgosRdpConfigurationFileModifier",
    "ArgosXmlConfigurationFileModifier",
    "ARGOS_VEHICLE_CLASSES_MAPPING",
    "ArgosMeasuringInstrumentUpdateEnvelope",
    "ArgosMeasuringInstrumentUpdateFileParser",
]

logger = logging.getLogger(__name__)


class ArgosVehicleClasses(IntEnum):
    NONE = 200
    CAR = 0
    BICYCLE = 1
    MOTORBIKE = 2
    CAR_W_TRAILER = 3
    TRANSPORTER_PASSENGER = 4
    TRANSPORTER_W_WINDOW = 4  # alternative name for backwards compatibility
    TRANSPORTER_CARGO = 5
    TRANSPORTER_WO_WINDOW = 5  # alternative name for backwards compatibility
    TRUCK = 6
    TRUCK_W_TRAILER = 7
    SEMI_TRAILER_TRUCK = 8
    BUS = 9
    MISC_VEHICLE = 100
    PEDESTRIAN = 10
    TRAIN = 11
    RIDER = 12
    PASSENGER_CAR = 13
    LIGHT_TRUCK = 14
    SINGLE_UNIT_TRUCK = 15
    COMBINATION_UNIT_TRUCK = 16
    STATIC_OBJECT = 102


# The order of these classes is extremely important
ARGOS_VEHICLE_CLASSES_NAMES = (
    "None",
    "car",
    "bicycle",
    "motorbike",
    "car-trailer",
    "transporter-passenger",
    "transporter-cargo",
    "truck",
    "truck-with-trailer",
    "semi-trailer-truck",
    "bus",
    "misc-vehicle",
    "pedestrian",
    "train",
    "rider",
    "passenger-car",
    "light-truck",
    "single-unit-truck",
    "combination-unit-truck",
    "static-object",
)

ARGOS_VEHICLE_CLASSES_MAPPING = dict(
    zip(ARGOS_VEHICLE_CLASSES_NAMES, list(ArgosVehicleClasses))
)
# for backwards compatibility
ARGOS_VEHICLE_CLASSES_MAPPING["transporter-with-window"] = (
    ArgosVehicleClasses.TRANSPORTER_W_WINDOW
)
ARGOS_VEHICLE_CLASSES_MAPPING["transporter-without-window"] = (
    ArgosVehicleClasses.TRANSPORTER_WO_WINDOW
)


class ArgosMeasurementType(str, Enum):
    TRAFFIC = "traffic"
    SPEED = "speed"


@dataclass(frozen=True)
class ArgosDrawnLine:
    x1: float
    y1: float
    x2: float
    y2: float


@dataclass(frozen=True)
class ArgosDistanceLine(ArgosDrawnLine):
    name: str = None


@dataclass(frozen=True)
class ArgosPortLine(ArgosDrawnLine):
    name: str
    disabled: bool = False

    @property
    def line(self):
        return ArgosDrawnLine(self.x1, self.y1, self.x2, self.y2)

    @staticmethod
    def csv_header_row():
        return ["name,x1,y1,x2,y2"]

    @staticmethod
    def to_csv(port_lines: typing.Sequence[ArgosPortLine]) -> str:
        return "\n".join(
            ArgosPortLine.csv_header_row() + [pl.csv_row() for pl in port_lines]
        )

    def csv_row(self) -> str:
        return "{},{},{},{},{}".format(self.name, self.x1, self.y1, self.x2, self.y2)

    def to_dict(self, *, exclude: typing.List = None):
        # noinspection PyDataclass
        port_line_dict = asdict(self)
        if not exclude:
            return port_line_dict
        return {
            key: value for key, value in port_line_dict.items() if key not in exclude
        }


@dataclass(frozen=True)
class ArgosDistance:
    line: ArgosDistanceLine
    distance: int
    from_port_line: str
    to_port_line: str


@dataclass(frozen=True)
class ArgosPolygon:
    name: typing.Union[str, None]
    type: str
    port_lines: typing.List[ArgosPortLine]

    @property
    def _track_counting_points(self) -> typing.List[Point]:
        points = []
        for portline in self.port_lines:
            points.append(Point(portline.x1, portline.y1))
            points.append(Point(portline.x2, portline.y2))

        unique_points = []
        for point in points:
            is_unique = True
            for unique_point in unique_points:
                if np.array_equal(point, unique_point):
                    is_unique = False
                    break
            if is_unique:
                unique_points.append(point)
        return unique_points

    @property
    def track_counting_polygon(self) -> track_counting_geometry.Polygon:
        return track_counting_geometry.Polygon(points=self._track_counting_points)

    def to_dict(self, *, exclude: typing.List = None):
        # noinspection PyDataclass
        polygon_dict = asdict(self)
        if exclude:
            [polygon_dict.pop(exclude_key) for exclude_key in exclude]
        return polygon_dict


ArgosMeasuredDataType = typing.Sequence[typing.Dict[str, typing.Any]]
ArgosConfDataType = typing.Dict[str, typing.Any]


class ArgosPortLineValidationError(Exception):
    """Base exception raised when port line validation fails."""


class ArgosPolygonValidationError(Exception):
    """Base exception raised when polygon validation fails.
    Currently just to suppress unexpected exceptions"""


class ArgosCountryCodeValidationError(Exception):
    """Raised when country validation fails,"""


class ArgosPortLineTooShortError(ArgosPortLineValidationError):
    def __init__(self, port_line: ArgosPortLine, line_len: float):
        self.port_line = port_line
        self.line_len = line_len

        super().__init__(f"{port_line} length is too small ({line_len}).")


class ArgosPortLineInvalidError(ArgosPortLineValidationError):
    def __init__(self, port_line: ArgosPortLine, message=None):
        self.port_line = port_line

        super().__init__(f"{port_line} has identical points.")


class ArgosPortLineIdenticalPointsError(ArgosPortLineInvalidError):
    def __init__(self, port_line: ArgosPortLine, message=None):
        self.port_line = port_line
        self._message = message

        super().__init__(port_line, self._message or f"{port_line} is invalid.")


class ArgosMissingFileException(ParserError):
    pass


class ArgosNoDataFileException(ArgosMissingFileException):
    pass


class ArgosDataProcessorException(Exception):
    pass


class ArgosDataUtils:
    @classmethod
    def parse_duration(cls, duration) -> datetime.timedelta:
        try:
            str_time, str_fraction = duration.split(".")
        except ValueError:
            str_time = duration
            fraction = 0
        else:
            fraction = int(str_fraction + "0" * (6 - len(str_fraction)))
        hours, minutes, seconds = map(int, str_time.split(":"))
        return datetime.timedelta(
            hours=hours, minutes=minutes, seconds=seconds, microseconds=fraction
        )

    @classmethod
    def prepare_data(
        cls,
        data: typing.Iterable[typing.Sequence],
        start: datetime.datetime,
    ) -> typing.Generator[typing.Dict[str, typing.Any], None, None]:
        last_origin_ts: typing.Optional[datetime] = None
        last_dest_ts: typing.Optional[datetime] = None

        # This works for pretty much all versions of counting results file
        # If this flag is False, we don't subtract any timedelta from data timestamps
        is_v8_style_mot_file = None
        start_td = start - datetime.datetime.utcfromtimestamp(0).replace(
            tzinfo=pytz.UTC
        )

        for row in data:
            is_header_row = row[0] == "from_timestamp"
            if is_header_row:
                continue

            # Process origin timestamp
            origin_ts_str, destination_ts_str = row[0], row[2]
            if not origin_ts_str or not destination_ts_str:
                continue

            # Skip records with missing origin and/or destination timestamp
            if not row[0] or not row[2]:
                continue

            # Skip rows with vehicle class "unkown"
            if "unknown" == row[4]:
                continue

            try:
                origin_ts = datetime.datetime.strptime(
                    origin_ts_str, "%Y-%m-%d %H:%M:%S.%f%z"
                )
            except ValueError:
                # Account for times without fractional
                origin_ts = datetime.datetime.strptime(
                    origin_ts_str, "%Y-%m-%d %H:%M:%S%z"
                )

            if is_v8_style_mot_file is None:  # Specifically test for None
                is_v8_style_mot_file = origin_ts.year < 2000

            if is_v8_style_mot_file:
                origin_ts = origin_ts + start_td

            if last_origin_ts is not None and (
                origin_ts - last_origin_ts
            ) > datetime.timedelta(days=3):
                continue

            try:
                destination_ts = datetime.datetime.strptime(
                    destination_ts_str, "%Y-%m-%d %H:%M:%S.%f%z"
                )
            except ValueError:
                # Account for times without fractional
                destination_ts = datetime.datetime.strptime(
                    destination_ts_str, "%Y-%m-%d %H:%M:%S%z"
                )

            if is_v8_style_mot_file:
                destination_ts = destination_ts + start_td

            if last_dest_ts is not None and (
                destination_ts - last_dest_ts
            ) > datetime.timedelta(days=3):
                continue

            vehicle_class = ARGOS_VEHICLE_CLASSES_MAPPING[row[4]]
            if vehicle_class == ArgosVehicleClasses.MISC_VEHICLE:
                continue

            orig, destination = row[1], row[3]

            if orig == destination:
                continue

            qualifier = float(row[5])
            if qualifier > 1.0:
                qualifier = 1.0

            # This file has stations for pedestrians
            pedestrian_stations_ids = None
            if len(row) == 9 and row[8]:
                pedestrian_stations_ids = row[8].split("|")

            record = {
                "origin_ts": origin_ts,
                "destination_ts": destination_ts,
                "origin": orig,
                "destination": destination,
                "vehicle_class": vehicle_class,
                "qualifier": qualifier,
                "stations": pedestrian_stations_ids,
            }

            if len(row) > 7:
                try:
                    speed_mps = float(row[7])
                except ValueError:
                    pass
                else:
                    if speed_mps:  # Workaround for counting always setting speed to '0'
                        record["speed"] = int(speed_mps * 3.6)
                        if record["speed"] >= 2**16:
                            record["speed"] = 2**16 - 1

            yield record

            last_origin_ts = origin_ts
            last_dest_ts = destination_ts


@dataclass(config=ConfigDict(arbitrary_types_allowed=True, extra=Extra.allow))
class ArgosTrackCountingConfig(ConfigFileLoader):
    # vehicle_polygons: typing.Sequence[typing.Sequence[CountingLine]] = None
    # pedestrians_polygons: typing.Mapping[str, Polygon] = None
    # distances: typing.Sequence[DistanceData] = None
    lines: typing.Sequence[ArgosPortLine] = None
    pd_polygons: typing.Optional[typing.Sequence[ArgosPolygon]] = None
    speed_distances: typing.Optional[typing.Sequence[ArgosDistance]] = None
    measurement_type: str = ArgosMeasurementType.TRAFFIC
    fps: int = DEFAULT_FPS
    polygon_mode: bool = False
    pitch_angle: float = DEFAULT_CAMERA_PITCH_ANGLE
    vertical_fov: float = DEFAULT_CAMERA_VERTICAL_FOV
    elevation: float = DEFAULT_CAMERA_ELEVATION
    roll: float = DEFAULT_CAMERA_ROLL
    country: str = COUNTRY_CODE_GERMANY
    is_configured: bool = True
    argos_ui_version: str = ""
    detector_version: str = ""
    tracking_version: str = ""
    counting_version: str = ""

    def __post_init__(self):
        # Access the extra attributes from __pydantic_extra__
        extras = getattr(
            self,
            "__pydantic_extra__",
            {k: v for k, v in self.__dict__.items() if k not in self.__annotations__},
        )
        for key, value in extras.items():
            setattr(self, key, value)

    @property
    def pedestrians_polygons(self) -> typing.Mapping[str, Polygon]:
        if self.pd_polygons is None:
            return {}

        polygons = {}
        for polygon in self.pd_polygons:
            shapely_points = []
            x = []
            y = []
            for line in polygon.port_lines:
                if line.x1 not in x and line.y1 not in y:
                    shapely_points.append(Point(line.x1, line.y1))
                    x.append(line.x1)
                    y.append(line.y1)

                if line.x2 not in x and line.y2 not in y:
                    shapely_points.append(Point(line.x2, line.y2))
                    x.append(line.x2)
                    y.append(line.y2)

            polygons[polygon.name] = Polygon(shapely_points)
        return polygons

    @pedestrians_polygons.setter
    def pedestrians_polygons(self, pedestrians_polygons: typing.Mapping[str, Polygon]):
        if not pedestrians_polygons:
            self.pd_polygons = None
            return

        argos_polygons = []

        for i, (name, polygon) in enumerate(pedestrians_polygons.items()):
            port_lines = []
            for line in polygon.lines:
                port_line = ArgosPortLine(
                    name=f"{name}{chr(i+65)}",
                    x1=line.p1.x,
                    y1=line.p1.y,
                    x2=line.p2.x,
                    y2=line.p2.y,
                )
                port_lines.append(port_line)

            argos_polygon = ArgosPolygon(
                name=name,
                type="pedestrians",
                port_lines=port_lines,
            )
            argos_polygons.append(argos_polygon)

        self.pd_polygons = argos_polygons

    @property
    def vehicles_polygons(self) -> typing.Sequence[typing.Sequence[CountingLine]]:
        if self.lines is None:
            return []
        # noinspection PyDataclass
        return [[CountingLine.from_line_data(asdict(pl)) for pl in self.lines]]

    @vehicles_polygons.setter
    def vehicles_polygons(
        self, vehicles_polygons: typing.Sequence[typing.Sequence[CountingLine]]
    ) -> None:
        if not vehicles_polygons:
            self.lines = []
            return

        self.lines = [
            ArgosPortLine(
                name=cl.name,
                x1=cl.x1,
                y1=cl.y1,
                x2=cl.x2,
                y2=cl.y2,
                disabled=cl.disabled,
            )
            for cl in vehicles_polygons[0]
        ]

    @property
    def distances(self):
        if not self.speed_distances:
            return []

        return [
            DistanceData(
                distance_meters=d.distance / 100.0,
                from_line=CountingLine.from_line_data(asdict(self.lines[0])),
                to_line=CountingLine.from_line_data(asdict(self.lines[1])),
                distance_line=CountingLine.from_line_data(
                    dict(disabled=False, **asdict(d.line))
                ),
            )
            for d in self.speed_distances
        ]

    @distances.setter
    def distances(self, distances: typing.Sequence[DistanceData]) -> None:
        if not distances:
            self.speed_distances = []
            return

        self.speed_distances = [
            ArgosDistance(
                line=ArgosDistanceLine(
                    name=d.distance_line.name,
                    x1=d.distance_line.x1,
                    y1=d.distance_line.y1,
                    x2=d.distance_line.x2,
                    y2=d.distance_line.y2,
                ),
                distance=int(round(d.distance * 100)),
                from_port_line=d.from_line.name,
                to_port_line=d.to_line.name,
            )
            for d in distances
        ]

    @property
    def pedestrian_polygons(
        self,
    ) -> typing.Mapping[str, typing.Sequence[ArgosPortLine]]:
        polygons = {}
        for polygon in self.pd_polygons:
            polygons[polygon.name] = polygon.port_lines

        return polygons

    def update_from_mytd(
        self,
        lines: typing.Sequence[ArgosPortLine] = None,
        pd_polygons: typing.Sequence[ArgosPolygon] = None,
        speed_distances: typing.Sequence[ArgosDistance] = None,
    ) -> None:
        self.lines = lines
        self.pd_polygons = pd_polygons
        self.speed_distances = speed_distances

    def to_xml(self) -> str:
        # noinspection PyDataclass
        config_dict = {
            "debug_mode": 0,
            "polygon_mode": self.polygon_mode,
            "port_lines": {"line": [asdict(line) for line in self.lines]},
            "polygons": {"polygon": [asdict(polygon) for polygon in self.pd_polygons]},
            "versions": {
                "argos-ui": self.argos_ui_version,
                "detector": self.detector_version,
                "tracking": self.tracking_version,
                "counting": self.counting_version,
            },
            "video_data": {
                "fps": self.fps,
                "width": "",
                "height": "",
            },
            "pitch_angle": self.pitch_angle,
            "vertical_fov": self.vertical_fov,
            "elevation": self.elevation,
            "roll": self.roll,
        }

        return dict2xml(config_dict, wrap="root", indent="  ")


class ArgosTrackingResultProcessor:
    @classmethod
    def count_tracks(
        cls,
        *,
        f_tracking_results: typing.IO[bytes],
        counting_config: ArgosTrackCountingConfig,
        counting_status_cb: typing.Callable[[CountingStatus], None] = None,
        force_old_counting: bool = False,
        publish_incomplete_tracks: bool = False,
    ) -> typing.Generator[Track]:
        class_labels_f = io.StringIO("\n".join(ARGOS_VEHICLE_CLASSES_NAMES))

        counting_config = copy.copy(counting_config)
        if not counting_config.distances:
            counting_config.distances = []

        logger.info("Counting version %s", track_counting.__version__)

        for result in compute_tracks(
            mot_file=f_tracking_results,
            class_labels_file=class_labels_f,
            config=counting_config,
            track_joining=True,
            partner_guessing=False,  # currently produces too many wrong tracks
            magnetic_port_lines=True,
            counting_status_cb=counting_status_cb,
            counting_status_interval_in_s=5,
            force_old_counting=force_old_counting,
        ):
            last_passage = None
            for passage in result.passages:
                passage.data.enter_port_name = f'"{passage.data.enter_port_name}"'
                passage.data.exit_port_name = f'"{passage.data.exit_port_name}"'
                last_passage = passage
                yield passage
            if publish_incomplete_tracks:
                for invalid_track in result.broken_tracks:
                    if invalid_track.reason_code == Track.REASON_CODE_INCOMPLETE:
                        invalid_track.data.enter_port_name = (
                            f'"{last_passage.data.enter_port_name}"'
                        )
                        invalid_track.data.exit_port_name = (
                            f'"{last_passage.data.exit_port_name}"'
                        )
                        yield invalid_track


class ArgosDataFileParser:
    @classmethod
    def _data_generator(
        cls, f_data: typing.TextIO, **csv_kwargs
    ) -> typing.Generator[typing.Sequence, None, None]:
        for row in csv.reader(f_data, **csv_kwargs):
            yield row

    @classmethod
    def parse(
        cls,
        f_data: typing.TextIO,
        *,
        start: datetime.datetime,
    ) -> typing.Generator[typing.Dict[str, typing.Any], None, None]:
        try:
            yield from ArgosDataUtils.prepare_data(
                data=cls._data_generator(f_data, dialect=None, delimiter=","),
                start=start,
            )
        except ArgosDataProcessorException as exc:
            file_name = f"`{f_data.name}`" if hasattr(f_data, "name") else "Data file"
            raise ParserError(f"{file_name}: {exc})") from exc


class ArgosRdpConfigurationFileModifier:
    @staticmethod
    def get_port_lines_rdp(port_lines: list[ArgosPortLine]) -> Pb2Polygon:
        return Pb2Polygon(
            name="",
            lines=[
                Pb2Line(
                    name=line.name,
                    disabled=line.disabled,
                    p1x=line.x1,
                    p1y=line.y1,
                    p2x=line.x2,
                    p2y=line.y2,
                )
                for line in port_lines
            ],
        )

    @staticmethod
    def get_polygons_rdp(polygons: list[ArgosPolygon]) -> typing.Sequence[Pb2Polygon]:
        return [
            Pb2Polygon(
                name=p.name,
                lines=[
                    Pb2Line(
                        name=line.name,
                        disabled=line.disabled,
                        p1x=line.x1,
                        p1y=line.y1,
                        p2x=line.x2,
                        p2y=line.y2,
                    )
                    for line in p.port_lines
                ],
            )
            for p in polygons
        ]

    @staticmethod
    def get_distances_rdp(
        distances: typing.Sequence[ArgosDistance], port_lines: list[ArgosPortLine]
    ) -> typing.Sequence[Pb2DistanceData]:
        return [
            Pb2DistanceData(
                distance=distance.distance / 100.0,
                line=Pb2Line(
                    name="",
                    disabled=False,
                    p1x=distance.line.x1,
                    p1y=distance.line.y1,
                    p2x=distance.line.x2,
                    p2y=distance.line.y2,
                ),
                orthogonal_line_1=Pb2Line(
                    name=port_lines[0].name,
                    disabled=port_lines[0].disabled,
                    p1x=port_lines[0].x1,
                    p1y=port_lines[0].y1,
                    p2x=port_lines[0].x2,
                    p2y=port_lines[0].y2,
                ),
                orthogonal_line_2=Pb2Line(
                    name=port_lines[1].name,
                    disabled=port_lines[1].disabled,
                    p1x=port_lines[1].x1,
                    p1y=port_lines[1].y1,
                    p2x=port_lines[1].x2,
                    p2y=port_lines[1].y2,
                ),
            )
            for distance in distances
        ]

    @staticmethod
    def change_counting_lines_generator(
        f_rdp_in: typing.BinaryIO,
        port_lines: list[ArgosPortLine],
        polygons: list[ArgosPolygon],
        distances: typing.Sequence[ArgosDistance],
    ):
        loader = ProtobufLoader(f_rdp_in)
        for event in loader.rows(start_from_header=True):
            if isinstance(event, AnalysisStartEvent):
                event.configuration.vehicle_polygon.CopyFrom(
                    ArgosRdpConfigurationFileModifier.get_port_lines_rdp(port_lines)
                )

                del event.configuration.pedestrian_polygon[:]
                if polygons:
                    event.configuration.pedestrian_polygon.extend(
                        ArgosRdpConfigurationFileModifier.get_polygons_rdp(polygons)
                    )

                del event.configuration.distance_data[:]
                if distances:
                    event.configuration.distance_data.extend(
                        ArgosRdpConfigurationFileModifier.get_distances_rdp(
                            distances, port_lines
                        )
                    )

            serializer = ProtoSerializer()
            serialized_data = serializer.serialize(event)
            meta = serializer.generate_meta(event=event)
            serialized_meta = serializer.serialize_meta(meta)

            yield generate_data_block(serialized_meta + serialized_data)


class ArgosXmlConfigurationFileModifier:
    @staticmethod
    def get_port_lines_xml(port_lines: list[ArgosPortLine]):
        lines_el = ElementTree.Element("port_lines")
        for line in port_lines:
            child_el = ElementTree.Element("line")
            name = ElementTree.SubElement(child_el, "name")
            name.text = line.name
            disabled = ElementTree.SubElement(child_el, "disabled")
            disabled.text = str(int(line.disabled))

            p1x = ElementTree.SubElement(child_el, "p1x")
            p1x.text = str(line.x1)

            p1y = ElementTree.SubElement(child_el, "p1y")
            p1y.text = str(line.y1)

            p2x = ElementTree.SubElement(child_el, "p2x")
            p2x.text = str(line.x2)

            p2y = ElementTree.SubElement(child_el, "p2y")
            p2y.text = str(line.y2)

            lines_el.append(child_el)
        return lines_el

    @staticmethod
    def get_polygons_xml(
        polygons: typing.List[ArgosPolygon],
        vehicle_port_lines: typing.List[ArgosPortLine],
    ):
        polygons_el = ElementTree.Element("polygons")

        # Vehicle portlines data
        child_el = ElementTree.Element("polygon")
        ElementTree.SubElement(child_el, "name")
        type = ElementTree.SubElement(child_el, "type")
        type.text = "vehicles"
        child_el.append(
            ArgosXmlConfigurationFileModifier.get_port_lines_xml(vehicle_port_lines)
        )
        polygons_el.append(child_el)

        # Remaining polygons
        for polygon in polygons:
            child_el = ElementTree.Element("polygon")
            name = ElementTree.SubElement(child_el, "name")
            name.text = polygon.name
            type = ElementTree.SubElement(child_el, "type")
            type.text = polygon.type
            child_el.append(
                ArgosXmlConfigurationFileModifier.get_port_lines_xml(polygon.port_lines)
            )
            polygons_el.append(child_el)
        return polygons_el

    @staticmethod
    def get_distances_xml(distances: typing.Sequence[ArgosDistance]):
        distance_data_el = ElementTree.Element("distance_data")
        for distance in distances:
            distance_el = ElementTree.Element("distance")

            line_el = ElementTree.Element("distance_line")

            p1x = ElementTree.SubElement(line_el, "p1x")
            p1x.text = str(distance.line.x1)

            p1y = ElementTree.SubElement(line_el, "p1y")
            p1y.text = str(distance.line.y1)

            p2x = ElementTree.SubElement(line_el, "p2x")
            p2x.text = str(distance.line.x2)

            p2y = ElementTree.SubElement(line_el, "p2y")
            p2y.text = str(distance.line.y2)

            distance_el.append(line_el)

            meters = ElementTree.SubElement(distance_el, "meters")
            meters.text = str(distance.distance / 100.0)

            from_line = ElementTree.SubElement(distance_el, "from_line")
            from_line.text = str(distance.from_port_line)

            to_line = ElementTree.SubElement(distance_el, "to_line")
            to_line.text = str(distance.to_port_line)

            distance_data_el.append(distance_el)
        return distance_data_el

    @classmethod
    def change_counting_lines(
        cls,
        f_xml: typing.IO[bytes],
        port_lines: list[ArgosPortLine],
        polygons: list[ArgosPolygon],
        distances: typing.Sequence[ArgosDistance] = None,
    ) -> str:
        root = ArgosXmlConfigurationFileParser.get_root(f_xml)
        root_el_name = "".join(secrets.choice(string.ascii_letters) for _ in range(16))
        new_xml = ElementTree.Element(root_el_name)

        for child in root:
            if child.tag not in ("port_lines", "polygons", "distance_data"):
                new_xml.append(child)
            elif child.tag == "port_lines":
                if port_lines:
                    new_xml.append(cls.get_port_lines_xml(port_lines))
                if polygons:
                    new_xml.append(cls.get_polygons_xml(polygons, port_lines or []))
                if distances:
                    new_xml.append(cls.get_distances_xml(distances))

        rough_str = ElementTree.tostring(
            new_xml, xml_declaration=True, encoding="UTF-8"
        )
        parsed = minidom.parseString(rough_str)
        parsed = parsed.toprettyxml(indent="  ")
        # Replace root tag.
        # This breaks XML format, but else counting will not work.
        return parsed.replace(f"\n<{root_el_name}>", "").replace(
            f"\n</{root_el_name}>", ""
        )


class ArgosRdpConfigurationFileParser:
    @classmethod
    def parse(cls, f_rdp: typing.BinaryIO) -> typing.Optional[ArgosTrackCountingConfig]:
        loader = ProtobufLoader(f_rdp)
        for event in loader.rows(start_from_header=True):
            if isinstance(event, AnalysisStartEvent):
                loaded_config = StartEventConfigLoader(
                    event,
                    # Always use TRAFFIC since speed does return speeds only
                    # and no counting data.
                    ArgosMeasurementType.TRAFFIC,
                )
                return ArgosTrackCountingConfig(
                    measurement_type=loaded_config.measurement_type,
                    fps=loaded_config.fps,
                    country=loaded_config.country,
                    tracking_version=loaded_config.tracking_version,
                    polygon_mode=loaded_config.polygon_mode,
                    pitch_angle=loaded_config.pitch_angle,
                    vertical_fov=loaded_config.vertical_fov,
                    elevation=loaded_config.elevation,
                    roll=loaded_config.roll,
                    vehicles_polygons=loaded_config.vehicles_polygons,
                    pedestrians_polygons=loaded_config.pedestrians_polygons,
                    distances=loaded_config.distances,
                    is_configured=True,
                )


class ArgosXmlConfigurationFileParser:
    _MIN_COUNTING_LINE_LEN = 0.03

    @classmethod
    def _validate_drawn_line(cls, line: ArgosDrawnLine) -> ArgosDrawnLine:
        # Validation crashes the import. Just leave it. If s.th. is wrong with the lines
        # the user can correct it by re-counting.
        # line_len = math.sqrt((line.y1 - line.x1) ** 2 + (line.y2 - line.x2) ** 2)
        # if line_len < cls._MIN_COUNTING_LINE_LEN:
        #     raise ArgosPortLineValidationError(line, line_len)
        return line

    @classmethod
    def _parse_xml_counting_port_line(cls, line: ElementTree.Element) -> ArgosPortLine:
        pl = typing.cast(
            ArgosPortLine,
            cls._validate_drawn_line(
                ArgosPortLine(
                    **{
                        "disabled": bool(
                            int(getattr(line.find("disabled"), "text", "0"))
                        ),
                        "name": str(line.find("name").text),
                        "x1": float(line.find("p1x").text),
                        "y1": float(line.find("p1y").text),
                        "x2": float(line.find("p2x").text),
                        "y2": float(line.find("p2y").text),
                    }
                )
            ),
        )
        if pl.x1 == pl.x2 and pl.y1 == pl.y2:
            raise ArgosPortLineInvalidError(pl)
        return pl

    @classmethod
    def _parse_xml_counting_polygon_element(
        cls, polygon: ElementTree.Element
    ) -> ArgosPolygon:
        port_lines = []
        for line in polygon.find("port_lines"):
            try:
                port_lines.append(cls._parse_xml_counting_port_line(line))
            except ArgosPortLineValidationError as exc:
                logger.warning("Can not parse polygon element: %s", exc)

        polygon_type = polygon.find("type").text
        polygon_name = polygon.find("name").text

        return ArgosPolygon(
            **{
                "name": polygon_name if polygon_name else polygon_type,
                "type": polygon_type,
                "port_lines": port_lines,
            }
        )

    @classmethod
    def _parse_xml_distance_line(cls, line: ElementTree.Element) -> ArgosDistanceLine:
        return typing.cast(
            ArgosDistanceLine,
            cls._validate_drawn_line(
                ArgosDistanceLine(
                    **{
                        "x1": float(line.find("p1x").text),
                        "y1": float(line.find("p1y").text),
                        "x2": float(line.find("p2x").text),
                        "y2": float(line.find("p2y").text),
                    }
                )
            ),
        )

    @classmethod
    def _get_distance_in_cm_from_xml_element(
        cls, distance_element: ElementTree.Element
    ) -> int:
        meters_element = distance_element.find("meters")
        if meters_element is not None:
            return int(round(float(meters_element.text) * 100))
        cm_element = distance_element.find("cm")
        if cm_element is not None:
            return int(round(float(cm_element.text)))
        raise ParserError('Can not parse "Distance": "meters" element is missing')

    @classmethod
    def _parse_xml_distance_element(
        cls, distance_element: ElementTree.Element
    ) -> ArgosDistance:
        return ArgosDistance(
            **{
                "line": cls._parse_xml_distance_line(
                    distance_element.find("distance_line")
                ),
                "distance": cls._get_distance_in_cm_from_xml_element(distance_element),
                "from_port_line": distance_element.find("from_line").text,
                "to_port_line": distance_element.find("to_line").text,
            }
        )

    @classmethod
    def _parse_xml_port_lines_element(
        cls, port_lines_element: ElementTree.Element
    ) -> typing.Sequence[ArgosPortLine]:
        data = []
        for line in port_lines_element:
            try:
                data.append(cls._parse_xml_counting_port_line(line))
            except ValueError as exc:
                raise ParserError(f'Can not parse "PortLines": {exc}') from exc
            except KeyError as exc:
                raise ParserError(
                    f'Can not parse "PortLines": Key {exc} is missing'
                ) from exc
            except ArgosPortLineValidationError as exc:
                logger.warning("Can not parse pot line: %s", exc)
                continue
        return data

    @classmethod
    def _parse_xml(cls, f_xml: typing.IO[bytes]) -> typing.Dict[str, typing.Any]:
        polygon_data = {}
        root = cls.get_root(f_xml)
        data = {}
        for child in root:
            if child.tag == "polygons":
                polygon_data["pd_polygons"] = []

                for polygon in child:
                    argos_polygon_object = cls._parse_xml_counting_polygon_element(
                        polygon
                    )
                    if argos_polygon_object.type == "pedestrians":
                        # noinspection PyTypeChecker
                        polygon_data["pd_polygons"].append(argos_polygon_object)
                    elif argos_polygon_object.type == "vehicles":
                        polygon_data["lines"] = argos_polygon_object.port_lines
            elif child.tag == "port_lines":
                data["lines"] = cls._parse_xml_port_lines_element(child)
            elif child.tag == "distance_data":
                data["speed_distances"] = []
                for distance in child:
                    try:
                        data["speed_distances"].append(
                            cls._parse_xml_distance_element(distance)
                        )
                    except ValueError as exc:
                        raise ParserError(f'Can not parse "Distances": {exc}') from exc
                    except KeyError as exc:
                        raise ParserError(
                            f'Can not parse "Distances": Key {exc} is missing'
                        ) from exc
            elif child.tag == "pitch_angle":
                data["pitch_angle"] = float(child.text)
            elif child.tag == "vertical_fov":
                data["vertical_fov"] = float(child.text)
            elif child.tag == "elevation":
                data["elevation"] = float(child.text)
            elif child.tag == "roll":
                data["roll"] = float(child.text)
            elif child.tag == "polygon_mode":
                data["polygon_mode"] = bool(int(child.text))
            elif child.tag == "versions":
                for child_version in child:
                    if child_version.tag == "tracking":
                        data["tracking_version"] = child_version.text
            elif child.tag == "fps":
                data["fps"] = int(child.text)
            elif child.tag == "video_data":
                for child_video_data in child:
                    if child_video_data.tag == "fps":
                        data["fps"] = int(child_video_data.text)
            elif child.tag == "country":
                data["country"] = child.text

        # Override data if polygon mode
        if "polygon_mode" in data and data["polygon_mode"]:
            data = {**data, **polygon_data}

        if "lines" in data:
            if len(data["lines"]) < 2 and len(data.get("pd_polygons", [])) < 2:
                raise ParserError(
                    "Less than 2 port lines and less than 2 pedestrian polygons found"
                )
            if len(data["lines"]) > 16:
                raise ParserError("More than 16 port lines found")

        # Validate country
        if "country" in data and data["country"] not in (
            COUNTRY_CODE_GERMANY,
            COUNTRY_CODE_USA,
        ):
            raise ArgosCountryCodeValidationError(
                f"Country code '{data['country']}' is not in the list of recognized"
                " country codes."
            )

        return data

    @classmethod
    def get_root(cls, f_xml: typing.IO[bytes]) -> ElementTree.Element:
        # we need to decode ourselves since the XML file encoding is set to utf-16
        # but the file is not encoded in utf-16
        xml_str = f_xml.read().decode("utf-8")

        # workaround for missing root element
        if "<argos>" not in xml_str:
            xml_str = "{}\n</argos>".format(xml_str.replace("\n", "\n<argos>\n", 1))

        return ElementTree.fromstring(xml_str)

    @classmethod
    def parse(
        cls, f_configuration: typing.IO[bytes], file_name: str
    ) -> ArgosTrackCountingConfig:
        try:
            config_dict = cls._parse_xml(f_configuration)
        except ParserError as exc:
            raise ParserError(f"{str(exc)} (File: {file_name})") from exc

        return ArgosTrackCountingConfig(**config_dict)


@dataclass(kw_only=True)
class ArgosEnvelopeBase:
    serial: str
    key: str
    signature: typing.Optional[str] = None

    def __getitem__(self, name):
        return getattr(self, name)

    @property
    def without_key(self):
        self_copy = copy.copy(self)
        self_copy.key = "******"
        return self_copy

    def _get_header_lines(self):
        lines = [
            f"serial: {self.serial}",
            f"key: {self.key}",
        ]
        if self.signature:
            lines.append(f"signature: {self.signature}")
        return lines

    def to_file_str(self) -> str:
        return "\n".join(self._get_header_lines()) + "\n"

    def to_file(self, f: typing.BinaryIO):
        f.write(self.to_file_str().encode())


# noinspection PyDataclass
@dataclass(kw_only=True)
class ArgosEnvelope(ArgosEnvelopeBase):
    time: datetime.datetime
    end_time: typing.Optional[datetime.datetime] = None
    location: typing.Optional[str] = None
    ui_version: typing.Optional[str] = None
    detector_version: typing.Optional[str] = None
    tracking_version: typing.Optional[str] = None
    counting_version: typing.Optional[str] = None

    def _get_header_lines(self):
        lines = super()._get_header_lines()
        lines += [
            f"time: {str(self.time)}",
            f"location: {self.location}",
            f"ui_version: {self.ui_version}",
            f"detector_version: {self.detector_version}",
            f"tracking_version: {self.tracking_version}",
            f"counting_version: {self.counting_version}",
        ]
        if self.end_time:
            lines.append(f"end_time: {self.end_time}")
        return lines


class ArgosMeasurementFile:
    _SNAPSHOT_FILE_NAME = "snapshot.jpg"
    CONFIGURATION_FILE_NAME = "configuration.xml"
    _MOT_RESULTS_FILE_NAME = "motresults.csv"
    RDP_RESULTS_FILE_NAME = "rdp_format_tracking_log.bin"
    _OUTPUT_LOG_FILE_NAME = "output.log"
    _ERROR_LOG_FILE_NAME = "error.log"
    _TEGRASTATS_LOG_FILE_NAME = "tegrastats.log"

    DATA_FILE_NAME = "track_count_info.txt"

    MOD_CONFIGURATION_FILE_NAME = "mod_configuration.xml"

    _ARGOS_VERSION_NEW_SIGN = "v0.0.151"

    def __init__(
        self,
        f: typing.IO,
        envelope: ArgosEnvelope,
        allow_missing_signature: bool = False,
    ):
        super().__init__()
        self._file_obj = f
        self._envelope = envelope
        self._allow_missing_signature = allow_missing_signature

        self._decrypted_zip_password: typing.Optional[str] = None
        self._zip: typing.Optional[zipfile.ZipFile] = None

    @classmethod
    def create(
        cls,
        envelope: ArgosEnvelope,
        snapshot_f: typing.BinaryIO,
        configuration_f: typing.BinaryIO,
        tracking_results_f: typing.BinaryIO,
        counting_results_f: typing.Optional[typing.BinaryIO],
        is_rdp: bool = False,
    ):
        zip_buffer = io.BytesIO()
        for zipped_chunk in cls.generate_file(
            envelope=envelope,
            snapshot_f_gen=fp_to_iterable(snapshot_f),
            configuration_f_gen=fp_to_iterable(configuration_f),
            tracking_results_f_gen=fp_to_iterable(tracking_results_f),
            counting_results_f_gen=(
                fp_to_iterable(counting_results_f) if counting_results_f else None
            ),
            is_rdp=is_rdp,
        ):
            zip_buffer.write(zipped_chunk)
        zip_buffer.seek(0)
        return cls(zip_buffer, envelope=envelope)

    @classmethod
    def generate_file(
        cls,
        envelope: ArgosEnvelope,
        snapshot_f_gen: typing.Generator[bytes, None, None],
        configuration_f_gen: typing.Generator[bytes, None, None],
        tracking_results_f_gen: typing.Generator[bytes, None, None],
        counting_results_f_gen: typing.Optional[
            typing.Generator[bytes, None, None]
        ] = None,
        is_rdp: bool = False,
    ):
        yield envelope.to_file_str().encode() + b"\n"
        zip_stream = zipstream.ZipFile(mode="w", compression=zipstream.ZIP_DEFLATED)
        zip_stream.write_iter(cls._SNAPSHOT_FILE_NAME, snapshot_f_gen)
        zip_stream.write_iter(cls.CONFIGURATION_FILE_NAME, configuration_f_gen)
        zip_stream.write_iter(
            cls.RDP_RESULTS_FILE_NAME if is_rdp else cls._MOT_RESULTS_FILE_NAME,
            tracking_results_f_gen,
        )
        if counting_results_f_gen:
            zip_stream.write_iter(cls.DATA_FILE_NAME, counting_results_f_gen)

        yield from zip_stream

    def to_file(self, f):
        batch_copy_data(self._file_obj, f)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    @property
    def zip_password(self):
        if self._decrypted_zip_password:
            return self._decrypted_zip_password

        if not self._envelope.signature:
            return self._envelope.key

        raise AssertionError(
            "Measurement file has not been verified yet. Please run `.verify()` first."
        )

    @property
    def envelope(self):
        return self._envelope

    @property
    def file_obj(self):
        return self._file_obj

    def _zip_get_info_for_file(self, f_name: str) -> zipfile.ZipInfo:
        try:
            return self._get_zip().getinfo(f_name)
        except zipfile.BadZipFile as exc:
            raise ParserError(f"Can not extract file {f_name} ({exc})") from exc
        except KeyError as exc:
            raise ArgosMissingFileException(
                f"File {f_name} is missing from zip archive."
            ) from exc

    def _zip_extract_argos_file(self, f_name: str) -> typing.BinaryIO:
        zip_info = self._zip_get_info_for_file(f_name)
        self._file_obj.seek(zip_info.header_offset)
        try:
            return funzip(
                self._file_obj,
                length=zip_info.compress_size + 1024,
                password=self.zip_password,
            )
        except FunZipException as exc:
            raise ParserError(exc) from exc

    def _get_zip(self) -> zipfile.ZipFile:
        if self._zip:
            return self._zip

        assert hasattr(self._file_obj, "read"), "`f` should be a file-like object."
        try:
            self._zip = zipfile.ZipFile(self._file_obj)
        except zipfile.BadZipFile as exc:
            raise ParserError("Can not parse file ({})".format(exc)) from exc

        return self._zip

    def _verify_headers(self, headers: dict) -> bool:
        for header_key, header_value in headers.items():
            # key in envelope is still not decrypted while in headers it's already
            # decrypted and contains plain pass
            if header_key == "key":
                continue

            if not hasattr(self._envelope, header_key):
                raise ArgosInvalidHeadersException(
                    "Envelope does not have header {}".format(header_key)
                )

            if str(header_value) != str(self._envelope[header_key]):
                raise ArgosInvalidHeadersException(
                    "Header {} mismatch".format(header_key)
                )

        return True

    def verify(self, device_public_key: str, server_private_key: str) -> bool:
        if self._allow_missing_signature and not self._envelope.signature:
            return True
        try:
            decrypted_content = decrypt_data_from_device(
                self._envelope.key,
                self._envelope.signature,
                device_public_key=device_public_key,
                server_private_key=server_private_key,
            )

            if self._envelope.ui_version is not None and version.parse(
                self._envelope.ui_version
            ) >= version.parse(self._ARGOS_VERSION_NEW_SIGN):
                decrypted_headers = json.loads(decrypted_content)
                self._verify_headers(decrypted_headers)
                self._decrypted_zip_password = decrypted_headers["key"]
            else:
                self._decrypted_zip_password = decrypted_content
        except ArgosSignatureException as exc:
            raise ParserError() from exc
        except ArgosInvalidHeadersException as exc:
            raise ParserError(str(exc)) from exc
        except ArgosDecryptException as exc:
            if settings.DEBUG:
                self._decrypted_zip_password = "strong_zip_password"
            else:
                raise ParserError("Decryption of key failed.") from exc

        return True

    def parse_data(
        self, *, data_file_parse: typing.Optional[typing.Callable] = None
    ) -> typing.Generator[typing.Dict[str, typing.Any], None, None]:
        if data_file_parse is None:
            data_file_parse = ArgosDataFileParser.parse

        try:
            with self.extract_data_file()[0] as extracted_data_file:
                with io.TextIOWrapper(
                    extracted_data_file, encoding="utf-8"
                ) as f_data_txt:
                    return data_file_parse(f_data_txt, start=self._envelope.time)
        except ArgosMissingFileException as exc:
            raise ArgosNoDataFileException("Data file is missing.") from exc

    def parse_configuration(
        self, *, config_file_parse: typing.Optional[typing.Callable] = None
    ) -> ArgosTrackCountingConfig:
        try:
            self._zip_get_info_for_file(self._MOT_RESULTS_FILE_NAME)
        except ArgosMissingFileException:
            if config_file_parse is None:
                config_file_parse = ArgosRdpConfigurationFileParser.parse
            with self._extract_rdp_tracking_results_file()[0] as config_file:
                return config_file_parse(config_file)
        else:
            if config_file_parse is None:
                config_file_parse = ArgosXmlConfigurationFileParser.parse
            with self.extract_configuration_file()[0] as config_file:
                return config_file_parse(config_file, self.CONFIGURATION_FILE_NAME)

    def count_tracks_from_mot_file(
        self,
        *,
        counting_results_file: typing.TextIO,
        counting_config: ArgosTrackCountingConfig,
        count_tracks: typing.Optional[typing.Callable] = None,
        publish_incomplete_tracks: bool = False,
    ):
        if count_tracks is None:
            count_tracks = ArgosTrackingResultProcessor.count_tracks

        with self.extract_tracking_results_file()[0] as f_tracking_results:
            tracks = count_tracks(
                f_tracking_results=f_tracking_results,
                counting_config=counting_config,
                publish_incomplete_tracks=publish_incomplete_tracks,
            )
            counting_results_file.write(
                "\n".join([str(track.get_count_info()) for track in tracks])
            )

    def extract_snapshot_file(self) -> typing.Tuple[typing.IO[bytes], str]:
        return (
            self._zip_extract_argos_file(self._SNAPSHOT_FILE_NAME),
            self._SNAPSHOT_FILE_NAME,
        )

    def extract_tracking_results_file(self) -> typing.Tuple[typing.IO[bytes], str]:
        try:
            return self._extract_mot_tracking_results_file()
        except ArgosMissingFileException:
            return self._extract_rdp_tracking_results_file()

    def _extract_mot_tracking_results_file(
        self,
    ) -> typing.Tuple[typing.IO[bytes], str]:
        return (
            self._zip_extract_argos_file(self._MOT_RESULTS_FILE_NAME),
            self._MOT_RESULTS_FILE_NAME,
        )

    def _extract_rdp_tracking_results_file(
        self,
    ) -> typing.Tuple[typing.BinaryIO, str]:
        return (
            self._zip_extract_argos_file(self.RDP_RESULTS_FILE_NAME),
            self.RDP_RESULTS_FILE_NAME,
        )

    def extract_configuration_file(self) -> typing.Tuple[typing.IO[bytes], str]:
        return (
            self._zip_extract_argos_file(self.CONFIGURATION_FILE_NAME),
            self.CONFIGURATION_FILE_NAME,
        )

    def extract_output_log_file(
        self,
    ) -> typing.Tuple[typing.Union[None, typing.IO[bytes]], typing.Union[None, str]]:
        try:
            return (
                self._zip_extract_argos_file(self._OUTPUT_LOG_FILE_NAME),
                self._OUTPUT_LOG_FILE_NAME,
            )
        except ArgosMissingFileException:
            return None, None

    def extract_error_log_file(
        self,
    ) -> typing.Tuple[typing.Union[None, typing.IO[bytes]], typing.Union[None, str]]:
        try:
            return (
                self._zip_extract_argos_file(self._ERROR_LOG_FILE_NAME),
                self._ERROR_LOG_FILE_NAME,
            )
        except ArgosMissingFileException:
            return None, None

    def extract_tegrastats_log_file(
        self,
    ) -> typing.Tuple[typing.Union[None, typing.IO[bytes]], typing.Union[None, str]]:
        try:
            return (
                self._zip_extract_argos_file(self._TEGRASTATS_LOG_FILE_NAME),
                self._TEGRASTATS_LOG_FILE_NAME,
            )
        except ArgosMissingFileException:
            return None, None

    def extract_data_file(self) -> typing.Tuple[typing.IO[bytes], str]:
        try:
            # yeah, well... what was that again for????
            return (
                self._zip_extract_argos_file("track_count_info_clean.txt"),
                "track_count_info_clean.txt",
            )
        except ArgosMissingFileException:
            return (
                self._zip_extract_argos_file(self.DATA_FILE_NAME),
                self.DATA_FILE_NAME,
            )

    def close(self):
        if self._zip:
            self._zip.close()


class EnvelopeParserMixin:
    @staticmethod
    def _read_envelope_lines(f: typing.BinaryIO) -> typing.Generator[str, None, None]:
        while True:
            f_pos = f.tell()
            line = f.readline()
            if not line:
                break
            if line.startswith(b"PK"):
                f.seek(f_pos)
                break
            try:
                decoded_line = smart_text(line).strip()
            except UnicodeDecodeError as exc:
                raise ParserError("Not a valid argos measurement file.") from exc
            yield decoded_line


class ArgosMeasurementFileParser(EnvelopeParserMixin):
    @classmethod
    def _parse_envelope(
        cls, f: typing.BinaryIO, allow_missing_signature=False
    ) -> ArgosEnvelope:
        envelope = {}
        for line in cls._read_envelope_lines(f):
            if not line:
                continue

            key, _, value = line.partition(":")
            if value:
                envelope[key.strip()] = value.strip()

        if "serial" not in envelope:
            raise ParserError("Not a valid argos measurement file. Serial is missing.")
        if "time" not in envelope:
            raise ParserError("Not a valid argos measurement file. Time is missing.")
        if "key" not in envelope:
            raise ParserError("Not a valid argos measurement file. Key is missing.")
        if "signature" not in envelope and not allow_missing_signature:
            raise ParserError(
                "Not a valid argos measurement file. Signature is missing."
            )

        end_time = None
        if "end_time" in envelope:
            end_time = dateutil.parser.parse(envelope["end_time"])
            if is_naive(end_time):
                end_time = make_aware(end_time, timezone=pytz.utc)

        start_time = dateutil.parser.parse(envelope["time"])
        if is_naive(start_time):
            make_aware(start_time, timezone=pytz.utc)

        return ArgosEnvelope(
            location=envelope.get("location", envelope.get("ort", "")),
            time=start_time,
            end_time=end_time,
            serial=envelope["serial"],
            key=envelope.get("key", None),
            ui_version=envelope.get("ui_version", None),
            detector_version=envelope.get("detector_version", None),
            tracking_version=envelope.get("tracking_version", None),
            counting_version=envelope.get("counting_version", None),
            signature=envelope.get("signature", None),
        )

    @classmethod
    def parse_envelope(
        cls, measurement_file: typing.BinaryIO, allow_missing_signature=False
    ) -> ArgosMeasurementFile:
        return ArgosMeasurementFile(
            measurement_file,
            cls._parse_envelope(measurement_file, allow_missing_signature),
            allow_missing_signature=allow_missing_signature,
        )


@dataclass
class ArgosMeasuringInstrumentUpdateEnvelope(ArgosEnvelopeBase):
    pass


class ArgosMeasuringInstrumentUpdateFileParser(EnvelopeParserMixin):
    @classmethod
    def _parse_envelope(
        cls, f: typing.BinaryIO
    ) -> ArgosMeasuringInstrumentUpdateEnvelope:
        envelope = {}
        for line in cls._read_envelope_lines(f):
            if not line:
                continue

            key, _, value = line.partition(":")
            if value:
                envelope[key.strip()] = value.strip()

        if "serial" not in envelope:
            raise ParserError("Not a valid argos measurement file. Serial is missing.")
        if "key" not in envelope:
            raise ParserError("Not a valid argos measurement file. Key is missing.")
        if "signature" not in envelope:
            raise ParserError(
                "Not a valid argos measurement file. Signature is missing."
            )

        return ArgosMeasuringInstrumentUpdateEnvelope(
            serial=envelope.get("serial"),
            key=envelope.get("key"),
            signature=envelope.get("signature"),
        )

    @classmethod
    def parse_envelope(
        cls, update_file: typing.BinaryIO
    ) -> ArgosMeasuringInstrumentUpdateEnvelope:
        return cls._parse_envelope(update_file)
