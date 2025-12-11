import copy
import datetime
import io
import typing

import cv2
import numpy as np
import pytz
from google.protobuf.json_format import ParseDict
from google.protobuf.timestamp_pb2 import Timestamp
from track_counting import settings
from track_counting.component.active_tracks import ActiveTracks
from track_counting.component.protobuf import events_pb2
from track_counting.component.serializers.proto_serializer import ProtoSerializer
from track_counting.loaders.config_file_loader import ConfigFileLoader
from track_counting.settings import (
    COUNTRY_CODE_GERMANY,
    DEFAULT_CAMERA_ELEVATION,
    DEFAULT_CAMERA_PITCH_ANGLE,
    DEFAULT_CAMERA_ROLL,
    DEFAULT_CAMERA_VERTICAL_FOV,
    DEFAULT_FPS,
    VIDEO_HEIGHT,
    VIDEO_WIDTH,
)
from track_counting.track_counting import process_src_file

from measuring.exceptions import ArgosMeasurementUploadBrokenMotFileException
from measuring.utils.datastructures import AnalysisEventsType


class RDPTrackCountingFileWriter:
    """
    Provide methods to write data to RDP format files.
    """

    EVENT_START_TRAFFIC_ANALYSIS = "start_traffic_analysis"
    EVENT_STOP_TRAFFIC_ANALYSIS = "stop_traffic_analysis"

    # noinspection PyUnresolvedReferences
    def _get_reduced_quality_image(self, image_f: typing.IO[bytes]):
        image_array = np.frombuffer(image_f.read(), np.uint8)
        image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)

        _, encoded_image = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 15])
        frame = cv2.imdecode(encoded_image, cv2.IMREAD_COLOR)
        return cv2.imencode(".jpg", frame)[1]

    def _get_config_as_dict(self, config_f: typing.IO[bytes]):
        config_xml = ConfigFileLoader.load_xml_file(
            io.TextIOWrapper(config_f, encoding="utf-8")
        )

        empty_config = ConfigFileLoader(file=None, measurement_type="traffic")
        empty_config.load_counting_lines(config_xml)
        try:
            excluded_class_ids = [
                int(x) for x in str(config_xml.excluded_class_ids).split(",")
            ]
        except AttributeError:
            excluded_class_ids = []

        detector_name = str(config_xml.detector.object_class_names_file)
        first_index = config_xml.detector.first_valid_objectclass_index
        lines = []
        for line in empty_config.get_vehicles_lines():
            lines.append(
                {
                    "name": str(line.name),
                    "disabled": bool(line.disabled),
                    "p1x": float(line.x1),
                    "p1y": float(line.y1),
                    "p2x": float(line.x2),
                    "p2y": float(line.y2),
                }
            )
        vehicles_polygon = {"name": "", "lines": lines}
        pedestrian_polygons = []
        for polygon_name in empty_config.pedestrians_polygons.keys():
            polygon = empty_config.pedestrians_polygons[polygon_name]
            lines = []

            for line in polygon.lines:
                lines.append(
                    {
                        "name": "",
                        "p1x": float(line.p1.x),
                        "p1y": float(line.p1.y),
                        "p2x": float(line.p2.x),
                        "p2y": float(line.p2.y),
                    }
                )
            pedestrian_polygons.append({"name": str(polygon_name), "lines": lines})

        versions = getattr(config_xml, "versions", {})
        video_data = getattr(config_xml, "video_data", {})
        return {
            "debug_mode": bool(getattr(config_xml, "debug_mode", False)),
            "polygon_mode": bool(getattr(config_xml, "polygon_mode", False)),
            "excluded_class_ids": excluded_class_ids,
            "detector_class_name_file": detector_name,
            "detector_first_index": int(first_index),
            "gst_pipeline": str(getattr(config_xml, "video_pipeline", "")),
            "results_data_dir": str(getattr(config_xml.files, "results_data_dir", "")),
            "argos_ui_version": str(getattr(versions, "argos_ui", "")),
            "detector_version": str(getattr(versions, "detector", "")),
            "tracking_version": str(getattr(versions, "tracking", "")),
            "counting_version": str(getattr(versions, "counting", "")),
            "video_fps": float(getattr(video_data, "fps", DEFAULT_FPS)),
            "video_width": int(getattr(video_data, "width", VIDEO_WIDTH)),
            "video_height": int(getattr(video_data, "height", VIDEO_HEIGHT)),
            "pitch_angle": int(
                getattr(config_xml, "pitch_angle", DEFAULT_CAMERA_PITCH_ANGLE)
            ),
            "vertical_fov": int(
                getattr(config_xml, "vertical_fov", DEFAULT_CAMERA_VERTICAL_FOV)
            ),
            "elevation": int(
                getattr(config_xml, "elevation", DEFAULT_CAMERA_ELEVATION)
            ),
            "roll": int(getattr(config_xml, "roll", DEFAULT_CAMERA_ROLL)),
            "vehicle_polygon": vehicles_polygon,
            "pedestrian_polygon": pedestrian_polygons,
            "country": str(getattr(config_xml, "country", COUNTRY_CODE_GERMANY)),
        }

    def generate_start_event(
        self,
        config_f: typing.IO[bytes],
        image_f: typing.IO[bytes],
        data_start: datetime.datetime,
        data_end: datetime.datetime,
    ) -> events_pb2.AnalysisStartEvent:
        event = {
            "event_id": 1,
            "event_key": self.EVENT_START_TRAFFIC_ANALYSIS,
            "created_at": datetime.datetime.now().astimezone(pytz.UTC).isoformat(),
        }
        analysis_start_event = {
            "event": event,
            "configuration": self._get_config_as_dict(config_f),
            "measurement_start_time": data_start.isoformat(),
            "measurement_end_time": data_end.isoformat(),
        }
        start_event = ParseDict(analysis_start_event, events_pb2.AnalysisStartEvent())
        image = self._get_reduced_quality_image(image_f).tobytes()
        start_event.snapshot_image = image
        return start_event

    def generate_stop_event(self) -> events_pb2.AnalysisStopEvent:
        event = {
            "event_id": 0,
            "event_key": self.EVENT_STOP_TRAFFIC_ANALYSIS,
            "created_at": datetime.datetime.now().astimezone(pytz.UTC).isoformat(),
        }
        return ParseDict({"event": event}, events_pb2.AnalysisStopEvent())

    def _create_data_block(self, analysis_event: AnalysisEventsType) -> bytes:
        serializer = ProtoSerializer()
        separator_bytes = settings.PROTOBUF_SEPARATOR.encode("utf-8")
        return (
            separator_bytes
            + serializer.serialize_meta(self.generate_event_meta(analysis_event))
            + serializer.serialize(analysis_event)
        )

    def write_data_block_to_file(
        self, file: typing.IO[bytes], analysis_event: AnalysisEventsType
    ):
        file.write(self._create_data_block(analysis_event))

    def generate_event_meta(self, analysis_event) -> events_pb2.Metadata:
        return ProtoSerializer().generate_data_block_meta(analysis_event)

    def get_start_event_copy_with_adjusted_time(
        self,
        analysis_event: events_pb2.AnalysisStartEvent,
        data_start: datetime.datetime,
        data_end: datetime.datetime,
    ):
        new_event = copy.deepcopy(analysis_event)
        start_timestamp = Timestamp()
        start_timestamp.FromDatetime(data_start)
        end_timestamp = Timestamp()
        end_timestamp.FromDatetime(data_end)
        new_event.measurement_start_time.CopyFrom(start_timestamp)
        new_event.measurement_end_time.CopyFrom(end_timestamp)
        return new_event

    def generate_rdp_from_mot(
        self,
        mot_file: typing.IO[bytes],
        config_f: typing.IO[bytes],
        image_f: typing.IO[bytes],
        data_start: datetime.datetime,
        data_end: datetime.datetime,
    ):
        active_tracks = ActiveTracks()
        try:

            yield self._create_data_block(
                analysis_event=self.generate_start_event(
                    config_f=config_f,
                    image_f=image_f,
                    data_start=data_start,
                    data_end=data_end,
                ),
            )
            src_file_processor = process_src_file(mot_file, active_tracks)
            for proto_event in src_file_processor:
                yield self._create_data_block(proto_event)
        except (IOError, ValueError) as exc:
            raise ArgosMeasurementUploadBrokenMotFileException(self) from exc

        yield self._create_data_block(self.generate_stop_event())

    def mot_to_rdp(self, rdp_out_f: typing.IO, *args, **kwargs):
        for data_block in self.generate_rdp_from_mot(*args, **kwargs):
            rdp_out_f.write(data_block)
