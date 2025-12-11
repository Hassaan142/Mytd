import abc
import dataclasses
import json
import logging
import typing
from base64 import b64decode

from helpers.lambda_utils.datastructures import (
    MeasurementData,
    get_event_from_proto_str,
)
from helpers.lambda_utils.lambda_config import LambdaConfiguration

logger = logging.getLogger(f"lambda.{__name__}")


@dataclasses.dataclass
class EventContentHandler:
    # TODO: Now a generic content handler
    measurement_list: typing.List[MeasurementData]

    @property
    def total_proto_events_count(self):
        return sum([measurement.events_count for measurement in self.measurement_list])

    @property
    def has_data(self):
        return any(
            [
                measurement_data.events_count
                for measurement_data in self.measurement_list
            ]
        )

    @property
    def has_found_passages(self):
        return any(
            [
                len(measurement_data.outcomes)
                for measurement_data in self.measurement_list
            ]
        )

    def initialize_processing_states(
        self, lambda_config: LambdaConfiguration, **debug_kwargs
    ):
        [
            measurement_data.populate_processing_state(
                lambda_config=lambda_config, **debug_kwargs
            )
            for measurement_data in self.measurement_list
        ]

    def initialize_sorting_states(
        self, lambda_config: LambdaConfiguration, **debug_kwargs
    ):
        [
            measurement_data.populate_sorting_state(
                lambda_config=lambda_config, **debug_kwargs
            )
            for measurement_data in self.measurement_list
        ]

    def shelve_measurement_states(self):
        [measurement_data.shelve_state() for measurement_data in self.measurement_list]

    def sort_events(self):
        [measurement_data.sort_events() for measurement_data in self.measurement_list]

    def verify_continuity(self):
        [
            measurement_data.verify_continuity()
            for measurement_data in self.measurement_list
        ]

    def send_messages_to_sqs(self):
        [
            measurement_data.send_messages_to_sqs()
            for measurement_data in self.measurement_list
        ]

    def send_outcomes_to_kinesis(self):
        [
            measurement_data.send_outcomes_to_kinesis()
            for measurement_data in self.measurement_list
        ]

    def upload_events_to_s3(self):
        [
            measurement_data.upload_events_to_s3()
            for measurement_data in self.measurement_list
        ]


class EventExtractorBase(metaclass=abc.ABCMeta):
    @staticmethod
    @abc.abstractmethod
    def get_data_as_dict(record) -> dict:
        pass

    @classmethod
    def extract_data(cls, event: dict) -> EventContentHandler:
        """Extract main data from event grouped by measurement"""
        measurement_messages_map: typing.Dict[str, MeasurementData] = {}
        records = event.get("Records", [])
        logger.debug(f"Received {len(records)} records.")
        for record in records:
            data = cls.get_data_as_dict(record)
            device_id = data.get("device_id")
            measurement_id = data.get("measurement_id")

            if measurement_id not in measurement_messages_map:
                measurement_messages_map[measurement_id] = MeasurementData(
                    device_id=device_id, measurement_id=measurement_id, events=[]
                )

            proto_event_string = b64decode(data["payload"])
            measurement_messages_map[measurement_id].events.append(
                get_event_from_proto_str(proto_event_string)
            )

        return EventContentHandler(
            measurement_list=list(measurement_messages_map.values())
        )


class KinesisDataExtractor(EventExtractorBase):
    @staticmethod
    def get_data_as_dict(record) -> dict:
        raw_data = record["kinesis"]["data"]
        return json.loads(b64decode(raw_data).decode())


class SQSDataExtractor(EventExtractorBase):
    @staticmethod
    def get_data_as_dict(record) -> dict:
        return json.loads(record["body"])
