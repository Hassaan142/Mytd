# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

from django.test import TestCase
from rest_framework import serializers

from measuring.data.serializers import (
    MeasuringObjectMultiDirectionField,
    MeasuringObjectVehicleClassField,
)
from measuring.utils.datastructures import (
    MeasuringObjectMultiDirection,
    MeasuringObjectVehicleClass,
)


class MeasuringObjectVehicleClassFieldTestCase(TestCase):
    def setUp(self):
        self.field = MeasuringObjectVehicleClassField(max_length=3)

    def test_valid_input(self):
        self.assertEqual(
            self.field.run_validation(
                ["CAR", "MOTORBIKE", "TRANSPORTER_W_WINDOW", "TRANSPORTER_W_WINDOW"]
            ),
            [
                MeasuringObjectVehicleClass.CAR,
                MeasuringObjectVehicleClass.MOTORBIKE,
                MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW,
            ],
        )

    def test_invalid_choice(self):
        with self.assertRaises(serializers.ValidationError) as exc_info:
            self.field.run_validation(["CAR", "BIKE"])
        self.assertEqual(exc_info.exception.detail, ['"BIKE" is not a valid choice.'])

    def test_max_length(self):
        with self.assertRaises(serializers.ValidationError) as exc_info:
            self.field.run_validation(["CAR", "MOTORBIKE", "BICYCLE", "TRUCK"])
        self.assertEqual(
            exc_info.exception.detail,
            ["Ensure this field has no more than 3 elements."],
        )

    def test_output(self):
        self.assertEqual(
            self.field.to_representation(
                [
                    MeasuringObjectVehicleClass.TRUCK,
                    MeasuringObjectVehicleClass.SEMI_TRAILER_TRUCK,
                ]
            ),
            {"TRUCK", "SEMI_TRAILER_TRUCK"},
        )


class MeasuringObjectMultiDirectionFieldTestCase(TestCase):
    def setUp(self):
        self.field = MeasuringObjectMultiDirectionField(max_length=3)

    def test_valid_input(self):
        self.assertEqual(
            self.field.run_validation(["N", "W", "SW"]),
            [
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.W,
                MeasuringObjectMultiDirection.SW,
            ],
        )

    def test_invalid_choice(self):
        with self.assertRaises(serializers.ValidationError) as exc_info:
            self.field.run_validation(["N", "WS"])
        self.assertEqual(exc_info.exception.detail, ['"WS" is not a valid choice.'])

    def test_max_length(self):
        with self.assertRaises(serializers.ValidationError) as exc_info:
            self.field.run_validation(["N", "W", "S", "E"])
        self.assertEqual(
            exc_info.exception.detail,
            ["Ensure this field has no more than 3 elements."],
        )

    def test_output(self):
        self.assertEqual(
            self.field.to_representation(
                [MeasuringObjectMultiDirection.NW, MeasuringObjectMultiDirection.NE]
            ),
            {"NW", "NE"},
        )
