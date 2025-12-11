import base64

from google.protobuf.json_format import ParseDict
from track_counting.component.protobuf import events_pb2
from track_counting.component.serializers.proto_serializer import ProtoSerializer

from helpers.lambda_utils.types import AnalysisEventsType


def get_event_payload(
    event: AnalysisEventsType,
    measurement_start: str,
    sequence: int,
    base_64_encode: bool = True,
):
    serializer = ProtoSerializer()
    metadata = events_pb2.Metadata()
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
    return base64.b64encode(proto_str).decode() if base_64_encode else proto_str
