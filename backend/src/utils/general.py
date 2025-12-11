import typing

import datetime
import re
from packaging import version
import tempfile


def calculate_difference_in_hours(
    end_date: datetime.datetime, start_date: datetime.datetime
) -> float:
    return (end_date - start_date).total_seconds() / 3600


def get_upload_file_quota_hours(envelope) -> float:
    if envelope is None or envelope.end_time is None or envelope.time is None:
        return 0
    total_hours, remaining_minutes = divmod(
        calculate_difference_in_hours(envelope.end_time, envelope.time) * 60, 60
    )
    if remaining_minutes > 10:
        total_hours += 1
    return total_hours


def process_version_str(version_str: str) -> str:
    # Why would we get str "None" here? Seems wrong
    version_str = "0" if not version_str or version_str == "None" else version_str
    match = re.search(r"(\d+(\.\d+)*)", version_str)
    return match.group(1) if match else version_str


def select_latest_version(*version_strs: str):
    if not version_strs:
        return
    if len(version_strs) == 1:
        return version_strs[0]

    versions_info = []
    for version_str in version_strs:
        processed_version_str = process_version_str(version_str)
        try:
            versions_info.append(
                {
                    "original": version_str,
                    "processed": processed_version_str,
                    "parsed": version.parse(version_str),
                }
            )
        except (version.InvalidVersion, TypeError):
            continue

    return (
        max(versions_info, key=lambda x: x["parsed"])["original"]
        if versions_info
        else None
    )


def create_temp_file(file_content, suffix):
    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    try:
        temp_file.write(file_content)
        temp_file_path = temp_file.name
    finally:
        temp_file.close()
    return temp_file_path


def batch_copy_data(
    source_file: typing.IO,
    destination_file: typing.IO,
    batch_size=1024 * 1024 * 5,  # 5 Mb
):
    for chunk in iter(lambda: source_file.read(batch_size), ""):
        destination_file.write(chunk)
        if not chunk:
            break
