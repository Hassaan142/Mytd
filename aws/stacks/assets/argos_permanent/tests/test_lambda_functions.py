import os.path
from unittest import mock

import base64
import datetime
import json
import pytz
import random
import shutil
import sys
import unittest
from pathlib import Path
from track_counting.component.serializers.proto_serializer import ProtoSerializer

sys.path.append(os.path.abspath(Path(__file__).resolve().parent.parent))
from helpers.lambda_utils.event_source import LambdaEventSource

from scripts.utils.data_file import (
    get_events,
    get_message_body,
    generate_special_message,
)
from track_counting_lambda.lambda_function import handler


class TestLambdaFunction(unittest.TestCase):
    """
    TODO:
        - Requires Localstack in bitbucket pipelines
            - Test state saving for counting and sorting?
                - Probably can store in a text file?
    """

    def setUp(self):
        test_dir = os.path.abspath(Path(__file__).resolve().parent)
        self.device_serial = "42"
        self.live_measurement_tracks_filepath = os.path.join(
            test_dir, "data/turnich_payloads.json"
        )
        self.live_measurement_id = "d25200bd-dfa8-4399-b58b-32e06a15d95c"
        self.live_measurement_expected_sequence = list(range(1, 11))
        self.live_measurement_found_passages_filepath = os.path.join(
            test_dir, "data/turnich_passages.json"
        )

        self.scheduled_measurement_tracks_filepath = os.path.join(
            test_dir, "data/scheduled_payloads.bin"
        )
        self.scheduled_measurement_id = "ba0891f1-54c5-4d87-a8e7-d6b4b1a6ced8"
        self.scheduled_measurement_expected_sequence = list(range(1, 9))
        self.scheduled_measurement_found_passages_filepath = os.path.join(
            test_dir, "data/scheduled_passages.json"
        )

        self.sqs_max_message_size = 262144  # bytes

        self.output_dir = os.path.join(test_dir, "outcomes")

    def tearDown(self):
        shutil.rmtree(self.output_dir, ignore_errors=True)

    def _get_events(self, tracks_filepath, deice_serial="TEST"):

        return [
            event
            for event in get_events(
                input_file=tracks_filepath,
                default_device_serial=deice_serial,
            )
        ]

    def _test_sqs_message_size_and_get_sequence(self, data):
        serializer = ProtoSerializer()
        sequence = []
        for entry in data:
            self.assertLess(len(json.dumps(entry)), self.sqs_max_message_size)

            proto_event_str = base64.b64decode(
                json.loads(entry["MessageBody"])["payload"]
            )
            sequence.append(
                serializer.deserialize_meta(proto_event_str).message_meta.sequence
            )
        return sequence

    def _get_output_dir_for_test(self, test_name) -> str:
        return os.path.join(self.output_dir, test_name)

    def _get_events_for_counting(
        self,
        device_serial,
        measurement_id,
        tracks_filepath,
        add_heartbeat=False,
        add_measurement_end=False,
    ):
        assert (
            add_heartbeat ^ add_measurement_end
        ), "Only one of add_heartbeat or add_measurement_end should be True"
        last_measurement_start = None
        last_sequence = None
        events = []
        for event_data in self._get_events(tracks_filepath=tracks_filepath):
            last_measurement_start = event_data["measurement_start"]
            last_sequence = event_data["sequence"]
            events.append(
                get_message_body(
                    device_serial=device_serial,
                    event_source=LambdaEventSource.SQS,
                    entry={**event_data, "measurement_id": measurement_id},
                )
            )

        last_sequence = int(last_sequence) + 1
        if add_heartbeat:
            events.append(
                generate_special_message(
                    device_serial=device_serial,
                    measurement_id=measurement_id,
                    event_source=LambdaEventSource.SQS,
                    measurement_start=last_measurement_start,
                    sequence=last_sequence,
                    heartbeat=True,
                )
            )
            last_sequence += 1

        if add_measurement_end:
            events.append(
                generate_special_message(
                    device_serial=device_serial,
                    measurement_id=measurement_id,
                    event_source=LambdaEventSource.SQS,
                    measurement_start=last_measurement_start,
                    sequence=last_sequence,
                    measurement_end=True,
                )
            )
            last_sequence += 1

        return events

    def test_sorting_function(self):
        """Sorting should be as expected"""
        output_dir = self._get_output_dir_for_test("single_measurement_sorting")
        output_sorted_payloads_filepath = os.path.join(
            output_dir, "sorted_payloads.json"
        )
        events = []
        for event_data in self._get_events(
            tracks_filepath=self.live_measurement_tracks_filepath
        ):
            events.append(
                get_message_body(
                    device_serial=self.device_serial,
                    event_source=LambdaEventSource.KINESIS,
                    entry={**event_data, "measurement_id": self.live_measurement_id},
                )
            )

        random.shuffle(events)
        handler(
            {"Records": events},
            context=True,
            debug=True,
            debug__output_dir=output_dir,
            debug__output_to_file=True,
            debug__ignore_localstack=True,
        )

        # Load the output payloads and test sequence
        with open(output_sorted_payloads_filepath, "r") as file:
            data = json.load(file)

        sequence = self._test_sqs_message_size_and_get_sequence(
            data.get(self.live_measurement_id, [])
        )
        self.assertListEqual(sequence, self.live_measurement_expected_sequence)

    def test_multi_measurement_sorting_function(self):
        """Sorting should be as expected"""
        output_dir = self._get_output_dir_for_test("multiple_measurement_sorting")
        output_sorted_payloads_filepath = os.path.join(
            output_dir, "sorted_payloads.json"
        )
        events = [
            get_message_body(
                device_serial=self.device_serial,
                event_source=LambdaEventSource.KINESIS,
                entry={**event_data, "measurement_id": self.live_measurement_id},
            )
            for event_data in self._get_events(
                tracks_filepath=self.live_measurement_tracks_filepath
            )
        ]
        events += [
            get_message_body(
                device_serial=self.device_serial,
                event_source=LambdaEventSource.KINESIS,
                entry={**event_data, "measurement_id": self.scheduled_measurement_id},
            )
            for event_data in self._get_events(
                tracks_filepath=self.scheduled_measurement_tracks_filepath
            )
        ]

        random.shuffle(events)
        handler(
            {"Records": events},
            context=True,
            debug=True,
            debug__output_dir=output_dir,
            debug__output_to_file=True,
            debug__ignore_localstack=True,
        )

        # Load the output payloads and test sequence
        with open(output_sorted_payloads_filepath, "r") as file:
            data = json.load(file)

        live_measurement_sequence = self._test_sqs_message_size_and_get_sequence(
            data.get(self.live_measurement_id, [])
        )
        self.assertListEqual(
            live_measurement_sequence, self.live_measurement_expected_sequence
        )

        scheduled_measurement_sequence = self._test_sqs_message_size_and_get_sequence(
            data.get(self.scheduled_measurement_id, [])
        )
        self.assertListEqual(
            scheduled_measurement_sequence, self.scheduled_measurement_expected_sequence
        )

    def test_counting_function(self):
        output_dir = self._get_output_dir_for_test("single_measurement_counting")
        output_passages_filepath = os.path.join(output_dir, "found_passages.json")
        events = self._get_events_for_counting(
            device_serial=self.device_serial,
            measurement_id=self.live_measurement_id,
            tracks_filepath=self.live_measurement_tracks_filepath,
            add_heartbeat=True,
        )

        with mock.patch("datetime.datetime", wraps=datetime.datetime) as dt:
            # The heartbeat should have this date
            dt.now.return_value = datetime.datetime(2070, 1, 11, tzinfo=pytz.UTC)

            handler(
                {"Records": events},
                context=True,
                debug=True,
                debug__output_dir=output_dir,
                debug__output_to_file=True,
                debug__ignore_localstack=True,
            )

        # Load the output payloads and test
        with open(output_passages_filepath, "r") as file:
            data = json.load(file)
        with open(self.live_measurement_found_passages_filepath, "r") as file:
            expected_data = json.load(file)

        measurement_data = data.get(self.live_measurement_id, [])
        self.assertEqual(len(measurement_data), len(expected_data))
        self.assertListEqual(measurement_data, expected_data)

    def test_multi_measurement_counting_function(self):
        output_dir = self._get_output_dir_for_test("multiple_measurement_counting")
        output_passages_filepath = os.path.join(output_dir, "found_passages.json")
        events = self._get_events_for_counting(
            device_serial=self.device_serial,
            measurement_id=self.live_measurement_id,
            tracks_filepath=self.live_measurement_tracks_filepath,
            add_heartbeat=True,
        )

        # Add scheduled measurement events
        events += self._get_events_for_counting(
            device_serial=self.device_serial,
            measurement_id=self.scheduled_measurement_id,
            tracks_filepath=self.scheduled_measurement_tracks_filepath,
            add_heartbeat=False,
            add_measurement_end=True,
        )

        with mock.patch("datetime.datetime", wraps=datetime.datetime) as dt:
            # The heartbeat should have this date
            dt.now.return_value = datetime.datetime(2070, 1, 11, tzinfo=pytz.UTC)
            handler(
                {"Records": events},
                context=True,
                debug=True,
                debug__output_dir=output_dir,
                debug__output_to_file=True,
                debug__ignore_localstack=True,
            )

        # Load the output payloads and test
        with open(output_passages_filepath, "r") as outcomes_file:
            data = json.load(outcomes_file)
        with open(
            self.live_measurement_found_passages_filepath, "r"
        ) as expected_outcomes_file:
            live_measurement_expected_data = json.load(expected_outcomes_file)

        live_measurement_data = data.get(self.live_measurement_id, [])

        self.assertEqual(
            len(live_measurement_data), len(live_measurement_expected_data)
        )
        self.assertListEqual(live_measurement_data, live_measurement_expected_data)

        with open(
            self.scheduled_measurement_found_passages_filepath, "r"
        ) as expected_outcomes_file:
            scheduled_measurement_expected_data = json.load(expected_outcomes_file)

        scheduled_measurement_data = data.get(self.scheduled_measurement_id, [])
        self.assertEqual(
            len(scheduled_measurement_data), len(scheduled_measurement_expected_data)
        )
        self.assertListEqual(
            scheduled_measurement_data, scheduled_measurement_expected_data
        )

    def test_counting_function_handles_errors_gracefully(self):
        events = self._get_events_for_counting(
            device_serial=self.device_serial,
            measurement_id=self.live_measurement_id,
            tracks_filepath=self.live_measurement_tracks_filepath,
            add_heartbeat=True,
        )[1:]

        with mock.patch("datetime.datetime", wraps=datetime.datetime) as dt, mock.patch(
            "helpers.lambda_utils.datastructures.StateBase.update_error_details"
        ) as update_error_details_mock:
            # The heartbeat should have this date
            dt.now.return_value = datetime.datetime(2070, 1, 11)

            handler(
                {"Records": events},
                context=True,
                debug=True,
                debug__ignore_localstack=True,
            )
            self.assertTrue(update_error_details_mock.called)


if __name__ == "__main__":
    unittest.main()
