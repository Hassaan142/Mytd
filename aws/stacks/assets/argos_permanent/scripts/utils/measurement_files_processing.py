"""
NO LONGER MAINTAINED. But could be useful.
Contains all necessary code to convert MOT files to AnalysisDataEvent protobuf events
"""
import csv
import datetime
import os
import tempfile
import time

import cv2
import pytz
from google.protobuf.json_format import ParseDict
from track_counting.component.active_tracks import ActiveTracks
from track_counting.component.detected_object import DetectedObject
from track_counting.component.protobuf import events_pb2
from track_counting.component.protobuf.events_pb2 import AnalysisStopEvent
from track_counting.loaders.config_file_loader import ConfigFileLoader
from track_counting.settings import DATETIME_FORMAT
from track_counting.utils.date_parse import parse_mot_time

EVENT_START_TRAFFIC_ANALYSIS = "start_traffic_analysis"
EVENT_STOP_TRAFFIC_ANALYSIS = "stop_traffic_analysis"


class ReaderDialect(csv.excel):
    skipinitialspace = True


def is_tracklist_ready_to_publish(start_time, tracklist):
    current_time = time.time()
    time_diff = current_time - start_time
    message_size = len(tracklist.SerializeToString())
    if len(tracklist.tracks) > 0 and (time_diff >= 60 or message_size > 16000 * 0.9):
        return True
    return False


def process_mot_file(mot_file_path):
    last_frame_num = 0
    active_tracks = ActiveTracks()

    initial_timestamp = datetime.datetime.now().astimezone(tz=pytz.UTC)
    with open(mot_file_path, mode="r") as mot_file:
        reader = csv.DictReader(mot_file, dialect=ReaderDialect())
        # read MOT file line by line
        tracklist = events_pb2.AnalysisDataEvent()
        start_time = time.time()
        for row in reader:
            track_time_delta = parse_mot_time(row["timestamp"])
            new_datetime = initial_timestamp + track_time_delta
            new_datetime = new_datetime.replace(tzinfo=pytz.UTC)
            row["timestamp"] = new_datetime.strftime(DATETIME_FORMAT)
            detection = DetectedObject.from_data(detection_data=row)

            if detection.frame_num != last_frame_num:
                last_frame_num = detection.frame_num
                for finished_track in active_tracks.process_finished_tracks():
                    track = ParseDict(finished_track, events_pb2.Track())
                    tracklist.tracks.append(track)

                if is_tracklist_ready_to_publish(start_time, tracklist):
                    yield tracklist
                    start_time = time.time()
                    tracklist = events_pb2.AnalysisDataEvent()

            active_tracks.append_detection_to_track(detection)

        # process left tracks which are not finished
        active_tracks.reset_frame_tracks()
        for finished_track in active_tracks.process_finished_tracks():
            track = ParseDict(finished_track, events_pb2.Track())
            tracklist.tracks.append(track)

        yield tracklist


def get_config_as_dict(xml_path):
    with open(xml_path, "r") as config_file:
        config_xml = ConfigFileLoader.load_xml_file(config_file)

    empty_config = ConfigFileLoader(file=None, measurement_type="traffic")
    empty_config.load_counting_lines(config_xml)
    excluded_class_ids = [int(x) for x in str(config_xml.excluded_class_ids).split(",")]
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

    return {
        "debug_mode": bool(config_xml.debug_mode),
        "polygon_mode": bool(config_xml.polygon_mode),
        "excluded_class_ids": excluded_class_ids,
        "detector_class_name_file": detector_name,
        "detector_first_index": int(first_index),
        "gst_pipeline": str(config_xml.video_pipeline),
        "results_data_dir": str(config_xml.files.results_data_dir),
        "argos_ui_version": str(getattr(config_xml.versions, "argos-ui")),
        "detector_version": str(config_xml.versions.detector),
        "tracking_version": str(config_xml.versions.tracking),
        "counting_version": str(config_xml.versions.counting),
        "video_fps": float(config_xml.video_data.fps),
        "video_width": int(config_xml.video_data.width),
        "video_height": int(config_xml.video_data.height),
        "pitch_angle": int(config_xml.pitch_angle),
        "vertical_fov": int(config_xml.vertical_fov),
        "vehicle_polygon": vehicles_polygon,
        "pedestrian_polygon": pedestrian_polygons,
        "country": str(getattr(config_xml, "country", "DEU")),
    }


# noinspection PyUnresolvedReferences
def get_reduced_quality_image(image_path):
    # load image into memory
    image = cv2.imread(image_path)

    # re-write image with reduced quality into /tmp
    tmp_image = os.path.join(tempfile.gettempdir(), "snapshot_reduced.jpg")
    cv2.imwrite(tmp_image, image, [cv2.IMWRITE_JPEG_QUALITY, 15])
    # reload reduced quality image into memory
    frame = cv2.imread(tmp_image)

    return cv2.imencode(".jpg", frame)[1]


def generate_start_event(
    xml_path: str,
    image_path: str,
) -> events_pb2.AnalysisStartEvent:
    event = {
        "event_id": 1,
        "event_key": EVENT_START_TRAFFIC_ANALYSIS,
        "created_at": datetime.datetime.now().astimezone(pytz.UTC).isoformat(),
    }
    analysis_start_event = {
        "event": event,
        "configuration": get_config_as_dict(xml_path),
        "measurement_start_time": datetime.datetime.now()
        .astimezone(tz=pytz.UTC)
        .isoformat(),
        "measurement_end_time": (
            datetime.datetime.now().astimezone(tz=pytz.UTC)
            + datetime.timedelta(hours=2)
        ).isoformat(),
    }
    start_event = ParseDict(analysis_start_event, events_pb2.AnalysisStartEvent())
    image = get_reduced_quality_image(image_path).tobytes()
    start_event.snapshot_image = image
    return start_event


def generate_stop_event() -> AnalysisStopEvent:
    event = {
        "event_id": 0,
        "event_key": EVENT_STOP_TRAFFIC_ANALYSIS,
        "created_at": datetime.datetime.now().astimezone(pytz.UTC).isoformat(),
    }
    return ParseDict({"event": event}, events_pb2.AnalysisStopEvent())
