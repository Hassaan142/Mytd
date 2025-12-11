#!/usr/bin/env python3
import argparse
import sys

from pathlib import Path

import csv

import datetime

import pytz

from .common.exceptions import ApplicationException
from .common.parse import parse_duration, find_delimiter


def main(file_path: str):
    original_file = Path(file_path)
    converted_tmp_file = Path(f"{file_path}_new.tmp")
    write_converted_tmp_file(str(original_file), str(converted_tmp_file))
    original_file.rename(f"{original_file}.bak")
    converted_tmp_file.rename(original_file)
    return 0


def write_converted_tmp_file(original_file_path: str, converted_tmp_file_path: str):
    with open(original_file_path, "r") as f_read:
        delimiter = find_delimiter(f_read, ", ")
        csv_reader = csv.reader(f_read, delimiter=delimiter)
        with open(converted_tmp_file_path, "w") as f_write:
            csv_writer = csv.writer(f_write)
            for i, row in enumerate(csv_reader):
                # Skip header line
                if i == 0:
                    continue
                row[0] = (
                    datetime.datetime.utcfromtimestamp(0).replace(tzinfo=pytz.utc)
                    + parse_duration(row[0])
                ).strftime("%Y-%m-%d %H:%M:%S.%f%z")
                row[2] = (
                    datetime.datetime.utcfromtimestamp(0).replace(tzinfo=pytz.utc)
                    + parse_duration(row[2])
                ).strftime("%Y-%m-%d %H:%M:%S.%f%z")
                csv_writer.writerow(row)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        prog="MigrateTrackCountInfoToV9",
        description=(
            f"Migrate timestamps in track_count_info.txt to new 9.x.x counting format. "
            f"Creates backup file (*.bak) with original content.\n"
            f"For example: `{Path(__file__).stem} -f <path-to-track-count-info-txt>"
        ),
    )
    parser.add_argument(
        "-f",
        "--file",
        help="Path to track_count_info.txt file",
        required=True,
    )
    _args = parser.parse_args()

    try:
        main(_args.file)
        sys.exit(0)
    except ApplicationException as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(-1)
