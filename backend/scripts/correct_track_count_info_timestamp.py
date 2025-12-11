#!/usr/bin/env python3
import argparse
import sys
import typing

from pathlib import Path

import csv

import datetime

from .common.parse import parse_duration
from .common.exceptions import ApplicationException


def main(file_path: str):
    original_file = Path(file_path)
    corrected_tmp_file = Path(f"{file_path}_new.tmp")
    write_corrected_tmp_file(str(original_file), str(corrected_tmp_file))
    original_file.rename(f"{original_file}.bak")
    corrected_tmp_file.rename(original_file)
    return 0


def write_corrected_tmp_file(original_file_path: str, corrected_tmp_file_path: str):
    last_duration = datetime.timedelta(0)
    add_offset = datetime.timedelta(0)
    with open(original_file_path, "r") as f_read:
        csv_reader = csv.reader(f_read)
        with open(corrected_tmp_file_path, "w") as f_write:
            csv_writer = csv.writer(f_write)
            for i, row in enumerate(csv_reader):
                # Skip header line
                if i == 0:
                    continue
                duration = parse_duration(row[0])
                seconds_diff = duration.total_seconds() - last_duration.total_seconds()
                if seconds_diff < -1800:
                    add_offset += datetime.timedelta(seconds=abs(seconds_diff))
                last_duration = duration

                row[0] = duration_string(duration + add_offset)
                row[2] = duration_string(parse_duration(row[2]) + add_offset)
                csv_writer.writerow(row)


def duration_string(duration: datetime.timedelta) -> str:
    days, hours, minutes, seconds, microseconds = get_duration_components(duration)

    string = "{:02d}:{:02d}:{:02d}".format(hours + days * 24, minutes, seconds)

    if microseconds:
        string += ".{:06d}".format(microseconds)

    return string


def get_duration_components(duration: datetime.timedelta) -> typing.Tuple[int, int, int, int, int]:
    days = duration.days
    seconds = duration.seconds
    microseconds = duration.microseconds

    minutes = seconds // 60
    seconds = seconds % 60

    hours = minutes // 60
    minutes = minutes % 60

    return days, hours, minutes, seconds, microseconds


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        prog="CorrectTrackCountInfoTimestamp",
        description=(
            f"Correct timestamps in track_count_info.txt. Creates backup file (*.bak) with original content.\n"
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
