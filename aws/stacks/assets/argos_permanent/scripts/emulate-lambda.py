import argparse
import dataclasses
import logging
import time
import typing

import urllib3
from urllib3.exceptions import InsecureRequestWarning

from _load_sys_path import noop
from helpers.lambda_utils.event_source import LambdaEventSource
from scripts.utils.data_file import (
    get_events,
    get_message_body,
    generate_special_message,
)
from scripts.utils.general import InputFileType
from track_counting_lambda.lambda_function import handler as lambda_handler

noop()

# Because we are disabling SSL verification on boto3 calls to localstack
urllib3.disable_warnings(InsecureRequestWarning)

logger = logging.getLogger("lambda")
logger.addHandler(logging.StreamHandler())
logger.setLevel("DEBUG")


@dataclasses.dataclass
class EmulatorConfig:
    device_serial: str
    input_file: str
    event_source: typing.Literal["sqs", "kinesis"]
    batch_size: int
    emulate_heartbeat_after: int

    @property
    def event_source_enum(self) -> LambdaEventSource:
        return LambdaEventSource(f"aws:{self.event_source}")


def get_batches(config: EmulatorConfig) -> typing.Generator[dict, None, None]:
    current_batch = []
    last_measurement_start = None
    last_sequence = 0
    last_device_id = None
    last_measurement_id = None
    for event_data in get_events(
        input_file=config.input_file,
        default_device_serial=config.device_serial,
    ):
        last_measurement_start = event_data["measurement_start"]
        last_sequence = event_data["sequence"]
        last_device_id = event_data["device_id"]
        last_measurement_id = event_data["measurement_id"]
        current_batch.append(
            get_message_body(
                device_serial=config.device_serial,
                event_source=config.event_source_enum,
                entry=event_data,
            )
        )
        if len(current_batch) >= config.batch_size:
            yield {"Records": current_batch}
            current_batch = []

    if len(current_batch):
        yield {"Records": current_batch}

    # This would only occur on the last measurement if a json-emulated run had multiple measurements in it
    if config.emulate_heartbeat_after:
        time.sleep(config.emulate_heartbeat_after)

        yield {
            "Records": [
                generate_special_message(
                    device_serial=last_device_id,
                    measurement_id=last_measurement_id,
                    event_source=config.event_source_enum,
                    measurement_start=last_measurement_start,
                    sequence=int(last_sequence) + 1,
                    heartbeat=True,
                )
            ]
        }


def verify_arguments(config: EmulatorConfig):
    if (
        InputFileType.get_input_file_type(config.input_file) == InputFileType.RDP
        and not config.device_serial
    ):
        raise ValueError("Need device serial to emulate RDP flies.")


def emulate_lambda_handler(config: EmulatorConfig):
    # Why not MOT Files? They require 3 different files. This could become very complicated and hard to track so it's
    # better to deal with them on a one-time basis instead of spending lots of time building functionality for legacy
    # formats.

    last_print_on = 0
    counter = 0
    for batch in get_batches(config):
        counter += len(batch.get("Records", []))
        lambda_handler(batch, context=None, debug=True)
        if counter > 0 and counter > last_print_on + 50:
            last_print_on = counter
            print(f"Processed {counter} events.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="""Emulate an RDP or a JSON file through the counting or sorting lambda function locally.
If running the counting function, make sure that continuity and sorting is done on the file to avoid issues.
If a JSON file is provided, it should be a list of dicts with "payload" key that contains the Protobuf string 
(The output of kinesis-view-records.py file).
""",
    )
    parser.add_argument(
        "input_file",
        type=str,
        help="Input file path. Can be have extension .json, or .bin.",
    )
    parser.add_argument(
        "--event-source",
        type=str,
        choices=["sqs", "kinesis"],
        default="sqs",
        help="Which source to emulate. Use 'kinesis' for sorting and 'sqs' for counting.\n"
        "Sorting function will send the output to an sqs instance on localstack while the counting function will send "
        "the output to a kinesis stream on localstack",
    )
    parser.add_argument(
        "--device-serial",
        required=False,
        type=str,
        help="Argos device serial, e.g. AG000001. If not provided, the serial in the data will be used but it should be"
        " registered in the MYTD2 instance where this script is going to run.\n"
        "If device serial is defined and the uploaded json contains data from more than one measurements, "
        "the script may cause unexpected errors if the data as same start time.",
    )
    parser.add_argument(
        "--batch-size",
        default=20,
        type=int,
        help="Batch size to use for a single lambda handler call.",
    )
    parser.add_argument(
        "--emulate-heartbeat-after",
        default=10,
        type=int,
        help="Amount of time in seconds before a heartbeat is emulated in the end. If not defined, no heartbeat message"
        " is sent to the lambda.",
    )

    _emulator_config: EmulatorConfig = EmulatorConfig(**parser.parse_args().__dict__)

    verify_arguments(_emulator_config)
    emulate_lambda_handler(_emulator_config)
