import argparse
import base64
import dataclasses
import json

from track_counting.track_counting import generate_data_block

from _load_sys_path import noop

noop()


@dataclasses.dataclass
class ConverterConfig:
    input_file: str
    output_rdp_file: str


def convert_json_to_rdp(args: ConverterConfig):
    data = json.load(open(args.input_file, "r"))
    with open(args.output_rdp_file, "wb") as rdp_fp:
        for block in data:
            payload = base64.b64decode(block["payload"])
            rdp_fp.write(generate_data_block(payload))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="""Convert a JSON file containing raw payloads to RDP file.
Json file should be a list of dicts with "payload" key that contains the Protobuf string (The output of 
kinesis-view-records.py file). 
""",
    )
    parser.add_argument(
        "input_file",
        type=str,
        help="File to read payloads from.",
    )
    parser.add_argument(
        "output_rdp_file",
        type=str,
        help="File to write the data to.",
    )
    _converter_config: ConverterConfig = ConverterConfig(**parser.parse_args().__dict__)

    convert_json_to_rdp(_converter_config)
