# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import datetime
import random

import factory
from django.utils import timezone
from google.protobuf.timestamp_pb2 import Timestamp

from measuring.data.models import (
    AggDataForTerminatedUploads,
    ArgosAnalysisTrackObject,
    ArgosMeasurementObject,
)
from measuring.utils.datastructures import (
    ArgosAnalysisTrack,
    ArgosAnalysisTrackPoint,
    MeasuringObjectVehicleClass,
)


class ArgosMeasurementObjectFactory(factory.DjangoModelFactory):
    class Meta:
        model = ArgosMeasurementObject

    timestamp = factory.Sequence(
        lambda n: timezone.now() - datetime.timedelta(minutes=n * 5)
    )
    vehicle_class = factory.LazyAttribute(
        lambda o: random.choice(list(MeasuringObjectVehicleClass))
    )
    origin_id = factory.LazyAttribute(
        lambda o: random.randint(1, len(o.data_set.directions))
    )
    destination_id = factory.LazyAttribute(
        lambda o: random.randint(1, len(o.data_set.directions))
    )
    speed = factory.LazyAttribute(lambda o: int(random.gauss(50, 3)))
    qualifier = 1.0
    object_id = factory.Sequence(lambda n: n)

    @classmethod
    def create_batch(cls, size, **kwargs):
        # Create the batch of objects
        objects = super().create_batch(size, **kwargs)

        AggDataForTerminatedUploads.objects.bulk_create(
            objects,
            batch_size=5000,
            ignore_conflicts=True,
        )

        return objects


def _random_absolute_value():
    return random.uniform(0, 1)


def create_fake_track_data(o: ArgosAnalysisTrackObject):
    max_points = 20
    # Create random points for track
    random_delta = datetime.timedelta(
        seconds=random.randint(
            0, int((o.data_set.data_end - o.data_set.data_start).total_seconds())
        )
    )
    track_start = o.data_set.data_start + random_delta

    points = []
    for i in range(0, random.randint(5, max_points)):
        bbox_width = _random_absolute_value()
        bbox_height = _random_absolute_value()
        area = bbox_width * bbox_height
        # 1 point per second
        point_timestamp_dt = track_start + datetime.timedelta(seconds=i)
        point_timestamp_pb = Timestamp()
        point_timestamp_pb.FromDatetime(point_timestamp_dt)

        points.append(
            ArgosAnalysisTrackPoint(
                position_x=_random_absolute_value(),
                position_y=_random_absolute_value(),
                bbox_width=bbox_width,
                bbox_height=bbox_height,
                area=area,
                timestamp=point_timestamp_pb.ToJsonString(),
                frame_num=i,
                consecutive_invisible_count=0,
                confidence=0.9,
                predicted_distance=0,
                distance=0,
            )
        )

    # Create track
    return ArgosAnalysisTrack(
        class_id=o.vehicle_class.int_value, average_score=0.9, points=points
    )


class ArgosAnalysisTrackObjectFactory(factory.DjangoModelFactory):
    class Meta:
        model = ArgosAnalysisTrackObject

    event_sequence = factory.Sequence(lambda n: n)
    track_id = factory.Sequence(lambda n: n)
    vehicle_class = factory.LazyAttribute(
        lambda o: random.choice(list(MeasuringObjectVehicleClass.all_without_groups))
    )
    track_data = factory.LazyAttribute(lambda o: create_fake_track_data(o))
    start_timestamp = factory.LazyAttribute(
        lambda o: o.track_data.first_point.timestamp_as_datetime
    )
    end_timestamp = factory.LazyAttribute(
        lambda o: o.track_data.last_point.timestamp_as_datetime
    )

    @classmethod
    def create_batch(cls, size, **kwargs):
        # Create the batch of objects
        objects = super().build_batch(size, **kwargs)

        ArgosAnalysisTrackObject.objects.bulk_create(
            objects,
            batch_size=5000,
            ignore_conflicts=True,
        )

        return objects
