from __future__ import annotations, print_function

import datetime
import enum
import io
import os.path
import typing
from dataclasses import asdict

import pytz
from django.conf import settings
from django.utils.functional import classproperty
from google.protobuf.timestamp_pb2 import Timestamp
from pydantic.dataclasses import dataclass
from track_counting.component.protobuf import events_pb2
from track_counting.loaders.class_loader import ClassLoader

from measuring.importing.argos import (
    ARGOS_VEHICLE_CLASSES_MAPPING,
    ArgosDataUtils,
    ArgosMeasurementFile,
)
from utils.django.fields import DjangoEnumFieldEnum, DjangoFieldStrIntEnumMeta
from utils.tusd import get_filename_from_tusd_file

VEHICLE_GROUP_PREFIX = "VEHICLE_GROUP_"
VEHICLE_GROUP_TOTAL_VALUE = "_VEHICLE_GROUP_TOTAL"
PEDESTRIANS = "PEDESTRIAN"

AnalysisEventsType = typing.Union[
    events_pb2.AnalysisDataEvent,
    events_pb2.AnalysisStopEvent,
    events_pb2.AnalysisResumeEvent,
    events_pb2.AnalysisErrorEvent,
    events_pb2.AnalysisStartEvent,
]


class MeasuringObjectMultiDirection(DjangoEnumFieldEnum):
    N = "N"
    W = "W"
    S = "S"
    E = "E"
    NW = "NW"
    SW = "SW"
    SE = "SE"
    NE = "NE"

    @classmethod
    def get_clockwise_sorted(cls) -> list[MeasuringObjectMultiDirection]:
        return [
            cls.N,
            cls.NE,
            cls.E,
            cls.SE,
            cls.S,
            cls.SW,
            cls.W,
            cls.NW,
        ]

    @classmethod
    def get_counter_clockwise_sorted(cls) -> list["MeasuringObjectMultiDirection"]:
        directions = list(reversed(cls.get_clockwise_sorted()))
        directions.insert(0, directions.pop(-1))
        return directions


class MeasuringObjectVehicleClassEnumMeta(DjangoFieldStrIntEnumMeta):
    def __iter__(self):
        for e in super().__iter__():
            if e.value != VEHICLE_GROUP_TOTAL_VALUE:
                yield e


class MeasuringObjectVehicleClass(
    DjangoEnumFieldEnum, metaclass=MeasuringObjectVehicleClassEnumMeta
):
    CAR = "CAR"
    BICYCLE = "BICYCLE"
    MOTORBIKE = "MOTORBIKE"
    CAR_W_TRAILER = "CAR_W_TRAILER"
    TRANSPORTER_W_WINDOW = "TRANSPORTER_W_WINDOW"
    TRANSPORTER_WO_WINDOW = "TRANSPORTER_WO_WINDOW"
    TRUCK = "TRUCK"
    TRUCK_W_TRAILER = "TRUCK_W_TRAILER"
    SEMI_TRAILER_TRUCK = "SEMI_TRAILER_TRUCK"
    BUS = "BUS"
    PEDESTRIAN = "PEDESTRIAN"
    TRAIN = "TRAIN"
    RIDER = "RIDER"
    PASSENGER_CAR = "PASSENGER_CAR"
    LIGHT_TRUCK = "LIGHT_TRUCK"
    SINGLE_UNIT_TRUCK = "SINGLE_UNIT_TRUCK"
    COMBINATION_UNIT_TRUCK = "COMBINATION_UNIT_TRUCK"
    VEHICLE_GROUP_1 = f"{VEHICLE_GROUP_PREFIX}1"
    VEHICLE_GROUP_2 = f"{VEHICLE_GROUP_PREFIX}2"
    VEHICLE_GROUP_3 = f"{VEHICLE_GROUP_PREFIX}3"
    VEHICLE_GROUP_TOTAL = VEHICLE_GROUP_TOTAL_VALUE

    @classproperty
    def all_without_groups(cls):
        return [vc for vc in list(cls) if not str(vc).startswith(VEHICLE_GROUP_PREFIX)]

    @classproperty
    def all_without_groups_and_without_pedestrians(cls):
        return [
            vc
            for vc in list(cls)
            if not str(vc).startswith(VEHICLE_GROUP_PREFIX)
            and not str(vc).startswith(PEDESTRIANS)
        ]

    @classproperty
    def groups_only(cls):
        return [vc for vc in list(cls) if str(vc).startswith(VEHICLE_GROUP_PREFIX)]

    @classproperty
    def vehicles_only(cls):
        return [
            vc
            for vc in list(cls)
            if vc != MeasuringObjectVehicleClass.PEDESTRIAN
            and vc != MeasuringObjectVehicleClass.BICYCLE
        ]

    @classproperty
    def vehicles_only_without_groups(cls):
        return [
            vc
            for vc in list(cls)
            if vc != MeasuringObjectVehicleClass.PEDESTRIAN
            and vc != MeasuringObjectVehicleClass.BICYCLE
            and not str(vc).startswith(VEHICLE_GROUP_PREFIX)
        ]

    def __lt__(self, other):
        return self.int_value < other

    def __gt__(self, other):
        return self.int_value > other


@dataclass(frozen=True)
class VehicleGroup:
    name: str
    classes: typing.List[MeasuringObjectVehicleClass]


class TeltonikaDeviceSeries(DjangoEnumFieldEnum):
    RUT = "rut"
    TRB = "trb"


@dataclass
class TeltonikaRMSConnectInfo:
    connect_url: str
    end_time_s_since_epoch: int

    @property
    def connect_end_time(self) -> datetime.datetime:
        return datetime.datetime.fromtimestamp(
            self.end_time_s_since_epoch, tz=datetime.timezone.utc
        )

    @property
    def connect_still_valid(self):
        return (
            datetime.datetime.fromtimestamp(
                self.end_time_s_since_epoch, tz=datetime.timezone.utc
            )
            - datetime.datetime.now(tz=datetime.timezone.utc)
        ).total_seconds() > 60


@dataclass
class InstrumentTeltonikaRMSInfo:
    device_series: TeltonikaDeviceSeries
    serial: str
    mac: str
    imei: str
    name: str
    password: str
    rms_device_id: typing.Optional[str] = None
    rms_access_ui_config_id: typing.Optional[str] = None
    rms_access_ssh_config_id: typing.Optional[str] = None
    rms_connect_info: typing.Optional[TeltonikaRMSConnectInfo] = None


class ArgosMeasuringInstrumentOperationMode(enum.Enum):
    """Must be in sync with measuring.models.ARGOS_OPERATION_MODE_CHOICES"""

    MOBILE = "mobile"
    MOBILE_ONLINE = "mobile_online"
    PERMANENT = "permanent"
    NEAR_REAL_TIME = "near-realtime"
    MOBILE_LTE_MYTD = "mobile_lte_mytd"


class CurrencyCode(DjangoEnumFieldEnum):
    EURO = "EUR"
    UNITED_STATES_DOLLAR = "USD"
    CANADIAN_DOLLAR = "CAD"
    BRITISH_POUND = "GBP"
    MEXICAN_PESO = "MXN"


@dataclass(config={"arbitrary_types_allowed": True})
class ArgosMeasurementTimeline:
    start: datetime.datetime
    end: datetime.datetime
    tus_filename_1: str = None
    tus_filename_2: str = None
    argos_filename_1: str = None
    argos_filename_2: str = None
    directory_identifier: str = None
    # TODO: Remove if no longer needed (probably the case)
    standard_delta: datetime.timedelta = None
    rdp_writer_f: io.FileIO = None
    completed: bool = False

    @property
    def tracking_results_filepath(self):
        return (
            os.path.join(
                settings.MEASUREMENT_TIMELINES_DIR,
                self.directory_identifier,
                ArgosMeasurementFile.RDP_RESULTS_FILE_NAME,
            )
            if self.directory_identifier
            else None
        )

    def set_file_names(self, filename1: str, filename2: str):
        measurement_filename_1 = (
            get_filename_from_tusd_file(filename1) if filename1 else None
        )
        measurement_filename_2 = (
            get_filename_from_tusd_file(filename2) if filename2 else None
        )

        start = self.start.strftime("%Y%m%d%H%M%S")
        end = self.end.strftime("%Y%m%d%H%M%S")
        self.tus_filename_1 = filename1
        self.argos_filename_1 = (
            os.path.splitext(measurement_filename_1)[0]
            if measurement_filename_1
            else f"measurement_1__{start}_{end}"
        )
        self.argos_filename_1 += f"__{start}_{end}"

        if measurement_filename_2:
            self.tus_filename_2 = filename2
            self.argos_filename_2 = (
                os.path.splitext(measurement_filename_2)[0]
                if measurement_filename_2
                else f"measurement_2__{start}_{end}"
            )
            self.argos_filename_2 += f"__{start}_{end}"

    def get_argos_file_path(self, file_number=1):
        filename = getattr(self, f"argos_filename_{file_number}", None)
        return os.path.join(
            settings.MEASUREMENT_TIMELINES_DIR,
            self.directory_identifier,
            f"{filename}.argos",
        )

    @property
    def dict(self):
        return asdict(self)


@dataclass
class KinesisDataEntry:
    data_type: str
    data: typing.Union[dict, str, None]
    device_id: str
    measurement_id: str
    object_id: int = None

    def get_result_row_as_dict(self, started_at: datetime.datetime):
        """
        Map records coming from Kinesis into the same record structure that
        :class:`measuring.importing.argos.ArgosDataUtils`'s ``prepare_data``
        function prepares for traditional-style measurements
        """

        if not self.data_type == "result_row":
            return None
        row_dict = list(
            ArgosDataUtils.prepare_data([self.data.split(",")], start=started_at)
        )

        return {**row_dict[0], "object_id": self.object_id} if row_dict else None


@dataclass
class ArgosCountingMeta:
    measurement_start_time: datetime.datetime = None
    measurement_end_time: datetime.datetime = None
    argos_ui_version: str = None
    detector_version: str = None
    tracking_version: str = None
    counting_version: str = None
    s3_files_dir: str = None


class ArgosPermanentImportProcessingStage(DjangoEnumFieldEnum):
    CREATE_MEASUREMENT = "create-measurement"
    PRE_PROCESS_RECORDS = "pre-process-records"
    CLEAN_MEASUREMENT_OBJECTS = "clean-measurement-objects"
    BULK_INSERT_RECORDS = "bulk-insert-records"
    UNKNOWN = "unknown"


@dataclass
class ArgosAnalysisTrackPoint:
    position_x: float
    position_y: float
    bbox_width: float
    bbox_height: float
    area: float
    timestamp: str
    frame_num: int
    consecutive_invisible_count: int
    confidence: float
    predicted_distance: float
    distance: float

    @property
    def timestamp_as_datetime(self) -> datetime.datetime:
        timestamp = Timestamp()
        timestamp.FromJsonString(self.timestamp)
        return timestamp.ToDatetime().replace(tzinfo=pytz.UTC)


@dataclass
class ArgosAnalysisTrack:
    """Single track result coming out of the proto events in tracking data file"""

    points: typing.List[ArgosAnalysisTrackPoint]
    class_id: int
    average_score: float

    @property
    def first_point(self):
        return min(self.points, key=lambda x: x.timestamp_as_datetime)

    @property
    def last_point(self):
        return max(self.points, key=lambda x: x.timestamp_as_datetime)

    @property
    def first_timestamp(self):
        return self.first_point.timestamp_as_datetime

    @property
    def last_timestamp(self):
        return self.last_point.timestamp_as_datetime

    def _get_argos_vehicle_class_from_mapping(
        self, country_code: typing.Literal["DEU", "USA"]
    ):
        vehicle_class_labels = ClassLoader.get_classes_by_country(country_code)
        label = vehicle_class_labels[self.class_id]
        return ARGOS_VEHICLE_CLASSES_MAPPING.get(label)

    def get_vehicle_class(
        self, country_code: typing.Literal["DEU", "USA"]
    ) -> typing.Optional[MeasuringObjectVehicleClass]:
        try:
            return MeasuringObjectVehicleClass(
                self._get_argos_vehicle_class_from_mapping(country_code).name
            )
        except (ValueError, KeyError, AttributeError):
            return None


# TODO: How to dynamically reproduce these when rebuilding the
#  track counting file from database
@dataclass
class ArgosAnalysisEventInfo:
    """This is just parsed using MessageToDict so created_at
    will be an iso-format string"""

    event_id: int
    event_key: str
    created_at: str = None


@dataclass
class ArgosAnalysisEvent:
    """Proto event result coming out of the tracking data file"""

    serial_number: str
    measurement_id: str
    tracks: typing.List[ArgosAnalysisTrack]
    event: ArgosAnalysisEventInfo = None
