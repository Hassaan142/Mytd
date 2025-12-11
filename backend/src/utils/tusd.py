from __future__ import annotations

import contextlib
import datetime
import json
import os
import typing
from pathlib import Path

from django.core.files.storage import default_storage
from django.utils import timezone

from utils.storages import storage_file_exists

TUSD_STORAGE_PATH_PREFIX = "tusd"


class TusdStorageException(Exception):
    pass


def get_tusd_path(filename):
    return os.path.join(TUSD_STORAGE_PATH_PREFIX, filename.split("+")[0])


def get_tusd_info_path(filename):
    return os.path.join(TUSD_STORAGE_PATH_PREFIX, f"{filename.split('+')[0]}.info")


@contextlib.contextmanager
def open_tusd_file(filename, *args, **kwargs):
    with default_storage.open(get_tusd_path(filename), *args, **kwargs) as f:
        yield f


def get_filename_from_tusd_file(filename):
    with default_storage.open(get_tusd_info_path(filename)) as info_f:
        info_data = json.load(info_f)
    return info_data.get("MetaData", {}).get("filename", filename)


def create_tusd_upload_from_file(
    file_path: str, file_type: str = "application/octet-stream"
) -> str:
    filename = os.path.basename(file_path)
    default_storage.copy_from_outside(file_path, get_tusd_path(filename))
    create_tusd_info_file(get_tusd_path(filename), file_type=file_type)
    return filename


def create_tusd_info_file(tusd_path: str, file_type: str = "application/octet-stream"):
    filename = os.path.basename(tusd_path)
    with default_storage.open(f"{tusd_path}.info", "w") as info_file:
        info_file.write(
            json.dumps(
                {
                    "ID": filename,
                    "Size": Path(default_storage.path(get_tusd_path(filename)))
                    .stat()
                    .st_size,
                    "SizeIsDeferred": False,
                    "Offset": 0,
                    "MetaData": {
                        "filename": filename,
                        "filetype": file_type,
                        "name": filename,
                        "relativePath": "null",
                        "type": file_type,
                    },
                    "IsPartial": False,
                    "IsFinal": False,
                    "PartialUploads": None,
                    "Storage": {
                        "Path": f"/srv/tusd-data/data/{filename}",
                        "Type": "filestore",
                    },
                }
            )
        )


def clean_tusd_file(filename: str):
    default_storage.delete(get_tusd_path(filename))
    default_storage.delete(get_tusd_info_path(filename))


def tusd_files_exist(filename: str):
    file_path = get_tusd_path(filename)
    info_file_path = get_tusd_info_path(filename)
    file_exists = storage_file_exists(default_storage, file_path)
    info_file_exists = storage_file_exists(default_storage, info_file_path)
    if file_exists and not info_file_exists:
        raise TusdStorageException(
            f"File {file_path} exists but corresponding .info file ({info_file_path})"
            " does not exist."
        )
    if info_file_exists and not file_exists:
        raise TusdStorageException(
            f"File {file_path} does not exist anymore but corresponding .info file"
            f" ({info_file_path}) does exist."
        )
    return all((file_exists, info_file_exists))


def tusd_clean(
    retention: datetime.timedelta = None,
) -> typing.List[str]:
    if not retention:
        retention = datetime.timedelta(days=1)
    cleaned_files = []
    for _, filenames in [default_storage.listdir(TUSD_STORAGE_PATH_PREFIX)]:
        info_filenames = [f for f in filenames if os.path.splitext(f)[1] == ".info"]
        for info_filename in info_filenames:
            if (
                default_storage.get_created_time(get_tusd_path(info_filename))
                < timezone.now() - retention
            ):
                with open_tusd_file(info_filename) as info_file:
                    data_file = json.loads(info_file.read()).get("ID")
                clean_tusd_file(data_file)
                cleaned_files.append(info_filename)
    return cleaned_files
