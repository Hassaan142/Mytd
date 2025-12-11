import argparse
import base64
import pickle

from _load_sys_path import noop
from helpers.lambda_utils.datastructures import MeasurementProcessingState

noop()


def main(arguments):
    with open(
        arguments.counting_state_file, "r" if arguments.base64_encoded else "rb"
    ) as file:
        data = file.read()
        pickled = base64.b64decode(data) if arguments.base64_encoded else data

        lambda_state: MeasurementProcessingState = pickle.loads(pickled)
        print(lambda_state)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "-f",
        "--counting-state-file",
        required=True,
        help="Path to Pickled counting state file (enable Base-64 flag if the data is encoded)",
    )
    parser.add_argument(
        "--base64-encoded",
        required=False,
        default=False,
        action="store_true",
        help="The file contains base_64 decoded data",
    )
    main(parser.parse_args())
