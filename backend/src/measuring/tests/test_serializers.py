# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import datetime
from collections import OrderedDict

import pytz
from django.test import TestCase
from django.utils.datastructures import MultiValueDict
from rest_framework import serializers

from measuring.data.serializers import ArgosAnalysisTrackObjectGETQuerySerializer
from measuring.serializers import MeasurementDataGETQuerySerializer
from measuring.utils.datastructures import MeasuringObjectVehicleClass


class MeasurementDataGETQuerySerializerTestCase(TestCase):

    def test_valid_input(self):
        serializer = MeasurementDataGETQuerySerializer(
            query_params=MultiValueDict(
                {
                    "start": ["2018-01-08T14:00:15.123Z"],
                    "end": ["2018-01-15T06:00:39.342340Z"],
                    "freq": [60],
                    "vehicleClasses": [
                        "MOTORBIKE",
                        "CAR",
                        "VEHICLE_GROUP_1",
                        "VEHICLE_GROUP_2",
                    ],
                }
            )
        )

        self.assertTrue(serializer.is_valid(raise_exception=True))
        self.assertEqual(
            serializer.validated_data,
            OrderedDict(
                (
                    (
                        "start",
                        datetime.datetime(
                            2018, 1, 8, 14, 0, 15, 123000, tzinfo=pytz.UTC
                        ),
                    ),
                    (
                        "end",
                        datetime.datetime(
                            2018, 1, 15, 6, 0, 39, 342340, tzinfo=pytz.UTC
                        ),
                    ),
                    (
                        "freq",
                        "60T",
                    ),
                    (
                        "vehicle_classes",
                        [
                            MeasuringObjectVehicleClass.MOTORBIKE,
                            MeasuringObjectVehicleClass.CAR,
                            MeasuringObjectVehicleClass.VEHICLE_GROUP_1,
                            MeasuringObjectVehicleClass.VEHICLE_GROUP_2,
                        ],
                    ),
                )
            ),
        )

    def test_default_input(self):
        serializer = MeasurementDataGETQuerySerializer(query_params=MultiValueDict({}))
        self.assertTrue(serializer.is_valid())
        self.assertEqual(
            serializer.validated_data,
            OrderedDict(
                (
                    (
                        "freq",
                        "15T",
                    ),
                    ("vehicle_classes", MeasuringObjectVehicleClass.all_without_groups),
                )
            ),
        )

    def test_start_greater_end(self):
        serializer = MeasurementDataGETQuerySerializer(
            query_params=MultiValueDict(
                {
                    "start": ["2018-03-08T00:00:00Z"],
                    "end": ["2018-02-08T00:00:00Z"],
                }
            )
        )
        with self.assertRaises(serializers.ValidationError) as exc_info:
            serializer.is_valid(raise_exception=True)
        self.assertEqual(
            exc_info.exception.detail,
            {"non_field_errors": ["Start must not be greater than end."]},
        )

    def test_start_end_range_grater_seven_days(self):
        serializer = MeasurementDataGETQuerySerializer(
            query_params=MultiValueDict(
                {
                    "start": ["2018-03-08T00:00:00Z"],
                    "end": ["2018-03-15T10:00:00Z"],
                }
            )
        )
        with self.assertRaises(serializers.ValidationError) as exc_info:
            serializer.is_valid(raise_exception=True)
        self.assertEqual(
            exc_info.exception.detail,
            {"non_field_errors": ["Start/end range must not be greater than 7 days."]},
        )


class ArgosAnalysisTrackObjectGETQuerySerializerTestCase(TestCase):

    def test_valid_input(self):
        serializer = ArgosAnalysisTrackObjectGETQuerySerializer(
            query_params=MultiValueDict(
                {
                    "vehicleClasses": [
                        "MOTORBIKE",
                        "CAR",
                        "VEHICLE_GROUP_1",
                        "VEHICLE_GROUP_2",
                    ],
                }
            )
        )
        self.assertTrue(serializer.is_valid())
        self.assertEqual(
            serializer.validated_data,
            {
                "vehicle_classes": [
                    MeasuringObjectVehicleClass.MOTORBIKE,
                    MeasuringObjectVehicleClass.CAR,
                    MeasuringObjectVehicleClass.VEHICLE_GROUP_1,
                    MeasuringObjectVehicleClass.VEHICLE_GROUP_2,
                ]
            },
        )

    def test_default_input(self):
        serializer = ArgosAnalysisTrackObjectGETQuerySerializer(
            query_params=MultiValueDict({})
        )
        self.assertTrue(serializer.is_valid())
        self.assertEqual(
            serializer.validated_data,
            {"vehicle_classes": MeasuringObjectVehicleClass.all_without_groups},
        )
