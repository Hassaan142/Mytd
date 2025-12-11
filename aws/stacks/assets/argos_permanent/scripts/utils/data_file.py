import base64
import datetime
import json
import pytz
import time
import typing
import uuid
from base64 import b64decode
from google.protobuf.json_format import ParseDict
from track_counting.component.protobuf import events_pb2
from track_counting.component.serializers.proto_serializer import ProtoSerializer
from track_counting.loaders.protobuf_loader import ProtobufLoader

from helpers.lambda_utils.event_source import LambdaEventSource
from scripts.utils.general import InputFileType
from scripts.utils.rdp_format_reading import get_event_payload


def get_batches_from_rdp_file(
    input_file: str,
    default_device_serial: str = None,
):
    input_file_handler = open(input_file, "rb")
    loader = ProtobufLoader(data_file=input_file_handler)

    measurement_start = datetime.datetime.now().astimezone(pytz.UTC).isoformat()
    sequence = 0
    measurement_uuid = str(uuid.uuid4())

    for event in loader.rows(start_from_header=True):
        sequence += 1
        yield {
            "device_id": default_device_serial,
            "measurement_id": measurement_uuid,
            "proto_event_str": get_event_payload(
                event=event,
                measurement_start=measurement_start,
                sequence=sequence,
                base_64_encode=False,
            ),
            "measurement_start": measurement_start,
            "sequence": sequence,
        }


def get_events_from_json_file(
    input_file: str,
    default_device_serial: str = None,
):
    with open(input_file, "r") as raw:
        data = json.load(raw)

    measurement_uuid = str(uuid.uuid4())

    print(f"Will send {len(data)} events.")
    for entry in data:
        yield {
            "device_id": default_device_serial or entry["device_id"],
            "measurement_id": measurement_uuid or entry["measurement_id"],
            "proto_event_str": b64decode(entry["payload"]),
            "measurement_start": entry["meta"]["messageMeta"]["measurementStart"],
            "sequence": entry["meta"]["messageMeta"]["sequence"],
        }


def get_events(
    input_file: str,
    default_device_serial: str = None,
) -> typing.Generator[dict, None, None]:
    batch_generator_function = None
    if InputFileType.get_input_file_type(input_file) == InputFileType.JSON:
        batch_generator_function = get_events_from_json_file
    if InputFileType.get_input_file_type(input_file) == InputFileType.RDP:
        batch_generator_function = get_batches_from_rdp_file

    yield from batch_generator_function(
        input_file=input_file,
        default_device_serial=default_device_serial,
    )


def get_message_body(device_serial: str, event_source: LambdaEventSource, entry: dict):
    payload = base64.b64encode(entry["proto_event_str"]).decode()
    body_str = json.dumps(
        {
            "device_id": device_serial or entry["device_id"],
            "measurement_id": entry["measurement_id"],
            "payload": payload,
        }
    )

    body_holder = (
        {
            "kinesis": {
                "kinesisSchemaVersion": "1.0",
                "partitionKey": device_serial or entry["device_id"],
                "sequenceNumber": "49644892535162474437997660292705098609221195005767450674",
                "data": base64.b64encode(body_str.encode()).decode(),
            }
        }
        if event_source == LambdaEventSource.KINESIS
        else {"body": body_str}
    )
    return {
        **body_holder,
        "approximateArrivalTimestamp": time.time(),
        "eventSource": event_source.value,
    }


def generate_special_message(
    device_serial: str,
    measurement_id: str,
    event_source: LambdaEventSource,
    measurement_start: str,
    sequence: int,
    heartbeat=False,
    measurement_end=False,
):
    assert (
        heartbeat ^ measurement_end
    ), "Only one of heartbeat and measurement_end should be true"
    event = None
    if heartbeat:
        event = events_pb2.AnalysisDataEvent()
    elif measurement_end:
        event = events_pb2.AnalysisStopEvent()

    if not event:
        raise Exception("Must decide at least one type of event.")

    serializer = ProtoSerializer()
    metadata = serializer.generate_meta(event)
    message_meta = ParseDict(
        {
            "measurement_start": measurement_start,
            "sequence": sequence,
        },
        events_pb2.MessageMeta(),
    )
    metadata.message_meta.CopyFrom(message_meta)
    metadata.event_type = serializer.get_event_enum(event)
    proto_str = serializer.serialize_meta(metadata) + serializer.serialize(data=event)

    return get_message_body(
        device_serial=device_serial,
        event_source=event_source,
        entry={
            "proto_event_str": proto_str,
            "device_id": device_serial,
            "measurement_id": measurement_id,
            "measurement_start": measurement_start,
            "sequence": sequence,
        },
    )
