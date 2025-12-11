# -*- coding: utf-8 -*-

from __future__ import annotations

import datetime
import io

from unittest import mock

import pytz
from django.test import TestCase

from measuring.data.random import generate_random_data_file


class RandomDataGenerationTest(TestCase):

    def test_generate_random_data_file(self):
        data_file = io.StringIO()

        gen_data = [
            (datetime.datetime(2018, 10, 10, 8, 1, 25, 334000, tzinfo=pytz.utc), 'North', 'West', 'CAR', 30, 100),
            (datetime.datetime(2018, 10, 10, 8, 3, 11, 425000, tzinfo=pytz.utc), 'West', 'East', 'CAR', 33, 100),
        ]

        track_ids = [16, 34]
        track_id_f = lambda ind: track_ids[ind]

        with mock.patch(
                'measuring.data.random.generate_random_data',
                autospec=True, return_value=gen_data) as generate_random_data:
            generate_random_data_file(
                data_file,
                start=datetime.datetime(2018, 10, 10, 8, tzinfo=pytz.utc),
                end=datetime.datetime(2018, 10, 13, 18, tzinfo=pytz.utc),
                distance=10,
                track_id_f=track_id_f,
                amount=2,
                directions=['North', 'South', 'West', 'East'],
                speed_mu=30,
                speed_sigma=3,
                vehicle_classes=(
                    'CAR', 'BICYCLE', 'MOTORBIKE', 'TRUCK', 'CAR_W_TRAILER',
                    'TRANSPORTER_W_WINDOW', 'TRUCK_W_TRAILER', 'BUS'),
                vehicle_class_weights=(
                    70, 5, 5, 5, 5, 3, 3, 4
                ),
                time_frame=(datetime.time(6), datetime.time(18)),
                qualifiers=(100, 75, 50),
                qualifier_weights=(90, 5, 5),
                microseconds=True
            )

        generate_random_data.assert_called_once_with(
            datetime.datetime(2018, 10, 10, 8, tzinfo=pytz.utc),
            datetime.datetime(2018, 10, 13, 18, tzinfo=pytz.utc),
            amount=2,
            speed_mu=30,
            speed_sigma=3,
            directions=['North', 'South', 'West', 'East'],
            vehicle_classes=(
                'CAR', 'BICYCLE', 'MOTORBIKE', 'TRUCK', 'CAR_W_TRAILER',
                'TRANSPORTER_W_WINDOW', 'TRUCK_W_TRAILER', 'BUS'),
            vehicle_class_weights=(
                70, 5, 5, 5, 5, 3, 3, 4
            ),
            time_frame=(datetime.time(6), datetime.time(18)),
            qualifiers=(100, 75, 50),
            qualifier_weights=(90, 5, 5),
            microseconds=True
        )

        data_file.seek(0)
        self.assertEqual(
            data_file.read(),
            '00:01:25.334 North 00:01:26.534 West CAR 100 trackID16\r\n'
            '00:03:11.425 West 00:03:12.516 East CAR 100 trackID34\r\n'
        )
        data_file.close()