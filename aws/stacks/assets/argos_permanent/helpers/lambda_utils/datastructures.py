from __future__ import annotations
import abc
import copy
import dataclasses
import datetime
import enum
import hashlib
import json
import logging
import lzma
import os
import pickle
import time
import typing
from base64 import b64encode
from hashlib import md5

import boto3
import pytz
from boto3.dynamodb.conditions import Key
from track_counting.component.counting_state import CountingState
from track_counting.component.measurement_config import MeasurementConfig
from track_counting.component.protobuf import events_pb2
from track_counting.component.serializers.proto_serializer import ProtoSerializer
from track_counting.geometry import Polygon
from track_counting.track_counting import generate_data_block

from helpers.lambda_utils.lambda_config import LambdaConfiguration
from helpers.lambda_utils.types import AnalysisEventsType

logger = logging.getLogger(f"lambda.{__name__}")

KINESIS_BATCH_SIZE = 500  # Kinesis hard limit


def pickle_and_compress(obj, protocol=5):
    return lzma.compress(pickle.dumps(obj, protocol=protocol))


@dataclasses.dataclass
class EventData:
    measurement_start: datetime.datetime
    sequence: int
    proto_event: AnalysisEventsType
    proto_event_str: bytes
    is_discontinuous: bool = False
    ttl: datetime.datetime = None

    @property
    def ttl_as_timestamp(self):
        return int(self.ttl.timestamp())

    def ttl_expires_in(self, minutes=10) -> bool:
        if not self.is_discontinuous or not self.ttl:
            return False
        return (
            self.ttl - datetime.datetime.now().astimezone(pytz.UTC)
        ).total_seconds() < minutes * 60

    @property
    def is_start_event(self):
        return isinstance(self.proto_event, events_pb2.AnalysisStartEvent)

    @property
    def is_data_event(self):
        return isinstance(self.proto_event, events_pb2.AnalysisDataEvent)

    @property
    def is_stop_event(self):
        return isinstance(self.proto_event, events_pb2.AnalysisStopEvent)

    @property
    def event_type(self):
        return type(self.proto_event)

    @property
    def b64_encoded_proto_event_str(self):
        return b64encode(self.proto_event_str).decode()

    @property
    def sqs_message_id(self):
        return hashlib.md5(
            "{}{}".format(self.measurement_start.isoformat(), self.sequence).encode()
        ).hexdigest()

    @property
    def sqs_message_group_id(self):
        return

    def get_sqs_message_deduplication_id(self, measurement_id):
        return "{}{}{}".format(
            measurement_id,
            self.measurement_start.isoformat(),
            self.sequence,
        )


@dataclasses.dataclass
class ArgosCountingMeta:
    measurement_start_time: str
    measurement_end_time: str
    s3_files_dir: str
    polygon_mode: str
    argos_ui_version: str
    detector_version: str
    tracking_version: str
    counting_version: str
    fps: str
    pitch_angle: str


@dataclasses.dataclass
class MeasurementData:
    device_id: str = None
    measurement_id: str = None
    events: typing.List[EventData] = None
    processing_state: "MeasurementProcessingState" = None
    sorting_state: "MeasurementSortingState" = None
    outcomes: typing.List[str] = dataclasses.field(default_factory=list)

    @staticmethod
    def _polygon_to_dict(polygon: Polygon):
        """Somewhat Mytd ArgosPolygon structure"""
        polygon_dict = dataclasses.asdict(polygon)

        polygon_dict["points"] = [
            [point.x, point.y] for point in polygon_dict.get("points", [])
        ]

        polygon_dict["lines"] = [
            {
                "x1": line["p1"].x,
                "y1": line["p1"].y,
                "x2": line["p2"].x,
                "y2": line["p2"].y,
            }
            for line in polygon_dict["lines"]
        ]
        return polygon_dict

    def _clean_config_dict(self, config_dict: dict):
        new_config_dict = copy.deepcopy(config_dict)

        new_config_dict["lines"] = [
            dataclasses.asdict(line) for line in config_dict["lines"]
        ]
        if config_dict.get("polygon"):
            new_config_dict["polygon"] = self._polygon_to_dict(config_dict["polygon"])

        # Can be an array, can be a dict. Actually, might not even need it

        vehicle_polygons: typing.Union[
            typing.List[Polygon], typing.Dict[str, Polygon]
        ] = config_dict.get("vehicles_polygons", [])

        if isinstance(vehicle_polygons, dict):
            new_config_dict["vehicles_polygons"] = {
                name: self._polygon_to_dict(polygon)
                for name, polygon in vehicle_polygons.items()
            }
        # Don't know how the array looks like. Might be faulty
        else:
            new_config_dict["vehicles_polygons"] = [
                self._polygon_to_dict(polygon) for polygon in vehicle_polygons
            ]

        new_config_dict["pedestrian_polygons"] = {
            name: self._polygon_to_dict(polygon)
            for name, polygon in config_dict.get("pedestrian_polygons", {}).items()
        }

        return new_config_dict

    def add_measurement_start_data(
        self,
        configuration: MeasurementConfig,
        meta: ArgosCountingMeta,
        snapshot_image: bytes,
    ):
        config_dict = vars(copy.deepcopy(configuration))
        config_dict = self._clean_config_dict(config_dict)

        self.outcomes.insert(
            0,
            json.dumps(
                {
                    "data_type": OutputDataTypes.SNAPSHOT.value,
                    "data": b64encode(snapshot_image).decode(),
                    "device_id": self.device_id,
                    "measurement_id": self.measurement_id,
                }
            ),
        )
        self.outcomes.insert(
            0,
            json.dumps(
                {
                    "data_type": OutputDataTypes.CONFIGURATION.value,
                    "data": {
                        "config": config_dict,
                        "meta": dataclasses.asdict(meta),
                    },
                    "device_id": self.device_id,
                    "measurement_id": self.measurement_id,
                }
            ),
        )

    def add_measurement_end_data(self):
        self.outcomes.append(
            json.dumps(
                {
                    "data_type": OutputDataTypes.MEASUREMENT_END_MARKER.value,
                    "data": None,
                    "device_id": self.device_id,
                    "measurement_id": self.measurement_id,
                }
            )
        )

    def add_heartbeat_data(self):
        self.outcomes.append(
            json.dumps(
                {
                    "data_type": OutputDataTypes.HEARTBEAT.value,
                    "data": {
                        "time": datetime.datetime.now().astimezone(pytz.UTC).isoformat()
                    },
                    "device_id": self.device_id,
                    "measurement_id": self.measurement_id,
                }
            )
        )

    def add_found_passages(self, passages: typing.List[str]):
        self.outcomes.extend(
            [
                json.dumps(
                    {
                        "data_type": OutputDataTypes.RESULT_ROW.value,
                        "data": found_passage,
                        "device_id": self.device_id,
                        "measurement_id": self.measurement_id,
                        "object_id": self.processing_state.latest_record_object_id,
                    }
                )
                for found_passage in passages
            ]
        )

    @property
    def tracks(self):
        tracks = []
        [
            tracks.extend(event.proto_event.tracks)
            for event in self.events
            if event.is_data_event
        ]
        return tracks

    @property
    def track_count(self):
        return len(self.tracks)

    @property
    def events_count(self):
        return len(self.events)

    @property
    def found_passages_count(self):
        return len(
            [
                outcome
                for outcome in self.outcomes
                if '"data_type": "result_row"' in outcome
            ]
        )

    def populate_processing_state(
        self, lambda_config: LambdaConfiguration, **debug_kwargs
    ):
        """Fetch or create processing state"""
        self.processing_state = MeasurementProcessingState(
            device_id=self.device_id,
            measurement_id=self.measurement_id,
            lambda_config=lambda_config,
            **debug_kwargs,
        )
        self.processing_state.unshelve()

    def populate_sorting_state(
        self,
        lambda_config: LambdaConfiguration,
        boto3_session_profile=None,
        **debug_kwargs,
    ):
        """Fetch or create sorting state"""
        self.sorting_state = MeasurementSortingState(
            device_id=self.device_id,
            measurement_id=self.measurement_id,
            lambda_config=lambda_config,
            boto3_session_profile=boto3_session_profile,
            **debug_kwargs,
        )
        self.sorting_state.unshelve()

    def shelve_state(self):
        # These two states can actually be treated within the same variable since both will never be needed together.
        logger.debug(f"Shelving state for {self.measurement_id}")
        if self.processing_state:
            if self.processing_state.lambda_config.is_lambda_function:
                logger.debug(self.processing_state)
            self.processing_state.shelve()
        elif self.sorting_state:
            if self.sorting_state.lambda_config.is_lambda_function:
                logger.debug(self.sorting_state)
            self.sorting_state.shelve()

    def sort_events(self):
        """Sort by timestamp is more than enough"""
        # Load older events
        discontinuous_events = self.sorting_state.unshelve_discontinuous_events()
        proto_events: typing.List[EventData] = self.events + discontinuous_events

        self.events = sorted(
            proto_events, key=lambda x: (x.measurement_start, x.sequence)
        )

    def verify_continuity(self):
        """
        Use event_id and timestamp to check if an event is missing from the middle.
        Events are sorted at this point, just check if continuity/sequence is intact.
        """
        continuous_events = []
        discontinuous_events = []
        sequence_broken = False

        # New event starts from 1, we check for current_sequence = last_sequence + 1
        last_event_sequence = self.sorting_state.last_event_sequence or 0
        last_event_measurement_start = self.sorting_state.last_event_measurement_start
        logger.debug(
            f"For measurement: {self.measurement_id}, "
            f"Last Sequence: {last_event_sequence} "
            f"Last Measurement Start: {last_event_measurement_start}"
        )
        for event in self.events:
            current_event_sequence = event.sequence
            current_event_measurement_start = event.measurement_start
            expected_sequence = last_event_sequence + 1
            logger.debug(
                f"Last Sequence: {last_event_sequence} "
                f"Current Sequence: {current_event_sequence}, Measurement Start: {current_event_measurement_start}\n"
                f"Expected Sequence: {expected_sequence} "
                f"Sequence Broken: {sequence_broken} "
            )

            if not last_event_measurement_start:
                last_event_measurement_start = current_event_measurement_start

            # Duplicate or older event
            if (
                current_event_measurement_start == last_event_measurement_start
                and current_event_sequence <= last_event_sequence
            ) or current_event_measurement_start < last_event_measurement_start:
                continue

            # If sequence has been broken, all events should be shelved
            if sequence_broken:
                discontinuous_events.append(event)
                continue

            if current_event_sequence != expected_sequence and (
                current_event_sequence != 1
            ):
                # If next event's ttl is only 10 minutes remaining, forget the lost message
                # (something is broken from the device)
                if event.ttl_expires_in(minutes=10):
                    logger.info(
                        "Ignoring previously lost event with sequence {} because event with sequence {} has less than "
                        "10 minutes ttl remaining".format(
                            expected_sequence, current_event_sequence
                        )
                    )
                else:
                    logger.info(
                        f"Some events are missing in `{self.measurement_id}`, these events will be shelved "
                        f"to fix the sequence in a later invocation.\n"
                        f"Last event sequence: {last_event_sequence} "
                        f"Current event sequence (break-off): {current_event_sequence}"
                    )
                    discontinuous_events.append(event)
                    sequence_broken = True
                    continue

            last_event_sequence = current_event_sequence
            last_event_measurement_start = current_event_measurement_start
            self.sorting_state.last_event_sequence = current_event_sequence
            self.sorting_state.last_event_measurement_start = event.measurement_start
            continuous_events.append(event)

        if discontinuous_events:
            logger.info(
                f"{len(discontinuous_events)} event(s) found that were out of sequence. Shelving them."
            )
            self.sorting_state.shelve_discontinuous_events(discontinuous_events)
        else:
            logger.info(f"Continuity of events verified.")

        self.events = continuous_events

    def _send_message_batch_to_sqs(
        self, entries, sqs_client, sorting_state: MeasurementSortingState
    ):
        logger.debug(f"Sending messages. {len(entries)} Packets")
        if not sorting_state.debug or not sorting_state.debug__ignore_localstack:
            sqs_client.send_message_batch(
                QueueUrl=sorting_state.lambda_config.sqs_raw_events_queue_url,
                Entries=entries,
            )

        if sorting_state.debug and sorting_state.debug__output_to_file:
            data = {}
            if os.path.exists(sorting_state.debug__output_sorted_payloads_filepath):
                with open(
                    sorting_state.debug__output_sorted_payloads_filepath, "r"
                ) as sorted_payloads_file:
                    data = json.load(sorted_payloads_file)

            if sorting_state.measurement_id not in data:
                data[sorting_state.measurement_id] = []
            data[sorting_state.measurement_id] += entries

            with open(
                sorting_state.debug__output_sorted_payloads_filepath, "w"
            ) as sorted_payloads_file:
                sorted_payloads_file.write(json.dumps(data))

    def send_messages_to_sqs(self):
        sqs_client = boto3.client(
            "sqs",
            self.sorting_state.lambda_config.aws_stack_region,
            **self.sorting_state.lambda_config.boto3_extra_client_kwargs,
        )

        if not self.events_count:
            # Can happen if all events are shelved
            logger.info(
                "No events in measurement {} of device {}".format(
                    self.measurement_id, self.device_id
                )
            )
            return

        logger.info(
            f"Sending messages from event sequence {self.events[0].sequence} to "
            f"{self.events[-1].sequence}"
        )
        batch_length = 10  # SQS Fifo hard limit
        # This way of getting message size might not be correct. Needs Verification.
        # Leaving flexibility of 12144 bytes (Max allowed is 262144)
        max_packet_size = 250000
        entries = []
        for index, e in enumerate(self.events):
            event: EventData = e  # Type hinting for dev

            packet = {
                "Id": event.sqs_message_id,
                "MessageBody": json.dumps(
                    {
                        "device_id": self.device_id,
                        "measurement_id": self.measurement_id,
                        "payload": event.b64_encoded_proto_event_str,
                    }
                ),
                "MessageDeduplicationId": event.get_sqs_message_deduplication_id(
                    self.measurement_id
                ),
                "MessageGroupId": self.measurement_id,
            }

            # Send packets if size or total messages cross threshold
            if (
                len(json.dumps(entries)) + len(json.dumps(packet)) > max_packet_size
                or len(entries) >= batch_length
            ):
                self._send_message_batch_to_sqs(
                    entries,
                    sqs_client=sqs_client,
                    sorting_state=self.sorting_state,
                )

                entries = []
            entries.append(packet)

        if entries:
            self._send_message_batch_to_sqs(
                entries,
                sqs_client=sqs_client,
                sorting_state=self.sorting_state,
            )

    def send_outcomes_to_kinesis(self):
        if not self.outcomes:
            return

        kinesis_client = boto3.client(
            "kinesis",
            self.processing_state.lambda_config.aws_stack_region,
            **self.processing_state.lambda_config.boto3_extra_client_kwargs,
        )

        outcomes = [
            {"Data": outcome, "PartitionKey": self.measurement_id}
            for outcome in self.outcomes
        ]

        # Write to file for testing purposes
        if self.processing_state.debug and self.processing_state.debug__output_to_file:
            data = {}
            if os.path.exists(self.processing_state.debug__output_passages_filepath):
                with open(
                    self.processing_state.debug__output_passages_filepath,
                    "r",
                ) as passages_file:
                    data = json.load(passages_file)

            data[self.measurement_id] = outcomes

            with open(
                self.processing_state.debug__output_passages_filepath,
                "w",
            ) as debug_file:
                debug_file.write(json.dumps(data))

            if self.processing_state.debug__ignore_localstack:
                return

        # Send to kinesis
        output_batches = [
            outcomes[index : index + KINESIS_BATCH_SIZE]
            for index in range(0, len(self.outcomes), KINESIS_BATCH_SIZE)
        ]

        for batch in output_batches:
            logger.debug("Sending batch")

            # Write output to kinesis stream
            if (
                not self.processing_state.debug
                or not self.processing_state.debug__ignore_localstack
            ):

                kinesis_client.put_records(
                    Records=batch,
                    StreamName=self.processing_state.lambda_config.kinesis_output_stream_name,
                )

    def upload_events_to_s3(self):
        s3_client = boto3.client(
            "s3",
            self.processing_state.lambda_config.aws_stack_region,
            **self.processing_state.lambda_config.boto3_extra_client_kwargs,
        )
        if (
            self.processing_state.debug
            and self.processing_state.debug__ignore_localstack
        ):
            return

        if not self.processing_state.is_scheduled_measurement:
            logger.info(
                f"Measurement {self.measurement_id} is live. Ignoring S3 Upload."
            )
            return

        measurement_base_dir = self.processing_state.get_s3_raw_data_dir_path()

        for event in self.events:
            rdp_block = generate_data_block(event.proto_event_str)
            file_name = "{event_seq}.{event_ts}_{event_hash}.rdp.block".format(
                event_seq=event.sequence,
                event_ts=event.measurement_start.timestamp(),
                event_hash=hashlib.md5(rdp_block).hexdigest(),
            )
            # Replace forward slashes in path (only happens when debugging in windows)
            s3_client.put_object(
                Key=os.path.join(measurement_base_dir, file_name).replace("\\", "/"),
                Bucket=self.processing_state.lambda_config.s3_raw_counting_data_bucket_name,
                Body=rdp_block,
            )


class OutputDataTypes(enum.Enum):
    CONFIGURATION = "configuration"
    SNAPSHOT = "snapshot"
    MEASUREMENT_END_MARKER = "measurement_end_marker"
    HEARTBEAT = "heartbeat"
    RESULT_ROW = "result_row"


def get_event_from_proto_str(
    proto_event_str,
    is_discontinuous: bool = False,
    ttl: datetime.datetime = None,
):
    serializer = ProtoSerializer()
    proto_event_meta = serializer.deserialize_meta(proto_event_str)
    proto_event = serializer.deserialize(proto_event_str)
    return EventData(
        measurement_start=proto_event_meta.message_meta.measurement_start.ToDatetime().replace(
            tzinfo=pytz.UTC
        ),
        sequence=proto_event_meta.message_meta.sequence,
        proto_event=proto_event,
        proto_event_str=proto_event_str,
        is_discontinuous=is_discontinuous,
        ttl=ttl,
    )


@dataclasses.dataclass
class StateBase(metaclass=abc.ABCMeta):
    device_id: str
    measurement_id: str
    lambda_config: LambdaConfiguration
    write_out_pickle_protocol = 5  # Python 3.8 supports Pickle V5 (yay)
    # When debugging in local, pass a profile name which will then convert all calls inside this state to that profile
    # Not needed with newer boto3 packages since they can read AWS_PROFILE variable but we are behind that boto3 version
    boto3_session_profile: str = None

    # Error Handling
    in_error_state: bool = False
    error_code: str = None
    event_sequence_on_first_error: int = 0
    event_start_timestamp_on_first_error: datetime.datetime = None
    event_sequence_on_last_error: int = 0
    event_start_timestamp_on_last_error: datetime.datetime = None
    events_in_error: int = 0

    # Debug info
    debug: bool = False
    debug__output_dir: str = None
    debug__output_sorted_payloads_filepath: str = None
    debug__output_passages_filepath: str = None
    debug__output_sorting_state_filepath: str = None
    debug__output_counting_state_filepath: str = None
    debug__output_to_file: bool = False
    debug__ignore_localstack: bool = False

    exclude_when_unshelving = [
        "boto3_session_profile",
        "boto3_session",
        "lambda_config",
    ]

    def __post_init__(self):
        if (
            self.debug
            and self.debug__output_to_file
            and not os.path.exists(self.debug__output_dir)
        ):
            os.makedirs(self.debug__output_dir, exist_ok=True)

        if self.debug and self.debug__output_to_file:
            self.debug__output_sorted_payloads_filepath = os.path.join(
                self.debug__output_dir, "sorted_payloads.json"
            )
            self.debug__output_passages_filepath = os.path.join(
                self.debug__output_dir, "found_passages.json"
            )
            self.debug__output_sorting_state_filepath = os.path.join(
                self.debug__output_dir, "sorting_state.txt"
            )
            self.debug__output_counting_state_filepath = os.path.join(
                self.debug__output_dir, "counting_state.txt"
            )

    @property
    def boto3_session(self):
        boto3_session_args = (
            {"profile_name": self.boto3_session_profile}
            if self.boto3_session_profile
            else {}
        )
        return boto3.Session(**boto3_session_args)

    @property
    def pickled_self(self):
        return pickle_and_compress(self, protocol=self.write_out_pickle_protocol)

    @property
    @abc.abstractmethod
    def dynamo_db_shelf_name(self) -> str:
        pass

    @abc.abstractmethod
    def pre_shelve_debug(self):
        pass

    def update_error_details(
        self,
        code: str,
        current_event_sequence: int,
        current_event_measurement_start_timestamp: datetime.datetime,
    ):
        self.in_error_state = True
        self.error_code = code
        if not self.event_sequence_on_first_error:
            self.event_sequence_on_first_error = current_event_sequence
            self.event_start_timestamp_on_first_error = (
                current_event_measurement_start_timestamp
            )
        self.event_sequence_on_last_error = current_event_sequence
        self.event_start_timestamp_on_last_error = (
            current_event_measurement_start_timestamp
        )
        self.events_in_error += 1

    def get_fields_for_unshelving(self) -> typing.List[dataclasses.Field]:
        return [
            field
            for field in dataclasses.fields(self)
            if field.name not in self.exclude_when_unshelving
        ]

    def _get_state_from_dynamodb(
        self,
    ) -> typing.Optional[
        typing.Union["MeasurementProcessingState", "MeasurementSortingState"]
    ]:
        dynamodb_client = self.boto3_session.client(
            "dynamodb",
            self.lambda_config.aws_stack_region,
            **self.lambda_config.boto3_extra_client_kwargs,
        )
        response = dynamodb_client.get_item(
            TableName=self.dynamo_db_shelf_name,
            Key={
                "device_id": {"S": self.device_id},
                "measurement_id": {"S": self.measurement_id},
            },
        )
        if response.get("Item", {}).get("pickled_state", {}).get("B", None):
            try:
                return pickle.loads(
                    lzma.decompress(response["Item"]["pickled_state"]["B"])
                )
            except (pickle.UnpicklingError, EOFError, FileNotFoundError):
                return None

    def shelve(self):
        if self.debug and self.debug__ignore_localstack:
            # Maybe store to file
            return
        dynamodb_client = self.boto3_session.client(
            "dynamodb",
            self.lambda_config.aws_stack_region,
            **self.lambda_config.boto3_extra_client_kwargs,
        )

        self.pre_shelve_debug()

        dynamodb_client.put_item(
            TableName=self.dynamo_db_shelf_name,
            Item={
                "device_id": {"S": self.device_id},
                "measurement_id": {"S": self.measurement_id},
                "pickled_state": {"B": self.pickled_self},
            },
        )

    def unshelve(self):
        """
        This does not conflict with create counting state function since that one is expected to be only called at
        the start of the measurement (unshelve function will not have set anything at that time)
        """
        if self.debug and self.debug__ignore_localstack:
            return
        logger.debug(f"Unshelving state from table: {self.dynamo_db_shelf_name}")
        # Load Already existing
        existing_processing_state = self._get_state_from_dynamodb()

        if existing_processing_state:
            [
                setattr(
                    self,
                    field.name,
                    getattr(existing_processing_state, field.name, None),
                )
                for field in self.get_fields_for_unshelving()
            ]


@dataclasses.dataclass
class MeasurementProcessingState(StateBase):
    counting_state: CountingState = None
    counting_meta: ArgosCountingMeta = None

    # Deduplication and continuity checking
    last_event_sequence: int = None
    last_event_measurement_start_timestamp: datetime.datetime = None
    _last_record_object_id: int = 0

    shelved_events_count: int = 0

    @property
    def dynamo_db_shelf_name(self):
        return self.lambda_config.dynamodb_counting_states_shelf_name

    @property
    def is_scheduled_measurement(self) -> bool:
        return bool(self.counting_meta and self.counting_meta.measurement_end_time)

    @property
    def latest_record_object_id(self) -> int:
        self._last_record_object_id += 1
        return self._last_record_object_id

    def get_s3_raw_data_dir_path(self):
        return os.path.join(
            self.lambda_config.s3_raw_counting_data_bucket_base,
            f"{self.device_id}_{self.measurement_id}",
        )

    def create_counting_meta(
        self,
        start_event: events_pb2.AnalysisStartEvent,
    ):
        counting_config = start_event.configuration
        start_time = start_event.measurement_start_time.seconds
        end_time = start_event.measurement_end_time.seconds

        self.counting_meta = ArgosCountingMeta(
            measurement_start_time=(
                start_event.measurement_start_time.ToDatetime()
                .replace(tzinfo=pytz.UTC)
                .isoformat()
                if start_time
                else None
            ),
            measurement_end_time=(
                start_event.measurement_end_time.ToDatetime()
                .replace(tzinfo=pytz.UTC)
                .isoformat()
                if end_time
                else None
            ),
            argos_ui_version=counting_config.argos_ui_version,
            detector_version=counting_config.detector_version,
            tracking_version=counting_config.tracking_version,
            counting_version=counting_config.counting_version,
            fps=counting_config.video_fps,
            pitch_angle=counting_config.pitch_angle,
            polygon_mode=counting_config.polygon_mode,
            s3_files_dir=self.get_s3_raw_data_dir_path(),
        )

    def pre_shelve_debug(self):
        if not self.lambda_config.is_lambda_function:
            return
        # Debug size information
        counting_state_length = len(pickle_and_compress(self.counting_state))
        pickled_self_length = len(self.pickled_self)
        logger.debug(
            f"Measurement Processing State Size: {pickled_self_length}bytes ({pickled_self_length / 1024}kb), "
            f"Counting State Size: {counting_state_length} bytes ({counting_state_length / 1024}kb)"
        )

        invalid_tracks_length = len(
            pickle_and_compress(self.counting_state.invalid_tracks)
        )
        logger.debug(
            f"Invalid tracks: {invalid_tracks_length}bytes ({invalid_tracks_length / 1024}kb)"
        )

        pending_passages_length = len(
            pickle_and_compress(self.counting_state.pending_passages)
        )
        logger.debug(
            f"Pending passages: {pending_passages_length}bytes ({pending_passages_length / 1024}kb)"
        )

        measurement_config_length = len(
            pickle_and_compress(self.counting_state.measurement_config)
        )
        logger.debug(
            f"Measurement config: {measurement_config_length}bytes ({measurement_config_length / 1024}kb)"
        )

        stats_calculator_length = len(
            pickle_and_compress(self.counting_state.stats_calculator)
        )
        logger.debug(
            f"Stats Calculator: {stats_calculator_length}bytes ({stats_calculator_length / 1024}kb)"
        )


@dataclasses.dataclass
class MeasurementSortingState(StateBase):
    # Deduplication and continuity checking
    last_event_measurement_start: datetime.datetime = None
    last_event_sequence: int = None
    continuity_broken: bool = False
    shelved_events_count: int = 0

    @property
    def dynamo_db_shelf_name(self):
        return self.lambda_config.dynamodb_sorting_states_shelf_name

    def shelve_discontinuous_events(self, events: typing.List[EventData]):
        dynamodb_client = self.boto3_session.client(
            "dynamodb",
            self.lambda_config.aws_stack_region,
            **self.lambda_config.boto3_extra_client_kwargs,
        )

        expiry_timestamp = int(
            time.time() + datetime.timedelta(minutes=15).total_seconds()
        )

        shelved_event_hashes = []

        for event in events:
            event_hash = md5(event.proto_event_str).hexdigest()
            # This is redundant, should not be needed
            if event_hash in shelved_event_hashes:
                continue
            shelved_event_hashes.append(event_hash)

            # This event is already present in the table. No need to push again
            if event.ttl:
                continue

            dynamodb_client.put_item(
                TableName=self.lambda_config.dynamodb_discontinuous_events_shelf_name,
                Item={
                    "event_hash": {"S": event_hash},
                    "measurement_id": {"S": self.measurement_id},
                    "device_id": {"S": self.device_id},
                    "event_id": {"N": str(event.sequence)},
                    "serialized_event": {"B": event.proto_event_str},
                    "_meta_ttl": {
                        "N": str(
                            event.ttl_as_timestamp if event.ttl else expiry_timestamp
                        )
                    },
                },
            )

        self.shelved_events_count = len(shelved_event_hashes)
        self.continuity_broken = True

    def unshelve_discontinuous_events(self) -> typing.List[EventData]:
        discontinuous_shelf = self.boto3_session.resource(
            "dynamodb",
            region_name=self.lambda_config.aws_stack_region,
            **self.lambda_config.boto3_extra_client_kwargs,
        ).Table(self.lambda_config.dynamodb_discontinuous_events_shelf_name)

        if not self.shelved_events_count:
            return []

        discontinuous_events = []
        last_evaluated_key = None
        while True:
            query_response = discontinuous_shelf.query(
                KeyConditionExpression=Key("measurement_id").eq(self.measurement_id),
                **(
                    {"ExclusiveStartKey": last_evaluated_key}
                    if last_evaluated_key
                    else {}
                ),
            )
            discontinuous_events += query_response.get("Items", [])
            last_evaluated_key = query_response.get("LastEvaluatedKey")
            if not last_evaluated_key:
                break

        self.continuity_broken = False
        self.shelved_events_count = 0

        events: typing.List[EventData] = []

        for event_message in discontinuous_events:
            ttl = datetime.datetime.utcfromtimestamp(
                int(event_message["_meta_ttl"])
            ).replace(tzinfo=pytz.UTC)
            events.append(
                get_event_from_proto_str(
                    event_message["serialized_event"].value,
                    is_discontinuous=True,
                    ttl=ttl,
                )
            )

        return events

    def pre_shelve_debug(self):
        pass
