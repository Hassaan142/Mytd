#!/usr/bin/env python3
import argparse
import sys

from pathlib import Path

import re

from getpass import getpass

import requests
from collections import OrderedDict

OBTAIN_TOKEN_URL = "https://api.mytrafficdata2.com/v1/accounts/token/"
UPLOAD_PATH_URL_TEMPLATE = "https://api.mytrafficdata2.com/v1/measuring/measuring-instruments/{serial}/patches/{patch_id}/"
serial_re = re.compile(r"AG[0-9]{7}")


class ApplicationException(Exception):
    pass


class AuthenticationFailedException(ApplicationException):
    pass


class UploadMeasuringInstrumentPatchFileException(ApplicationException):
    pass


def main(
    directory_path: str,
    patch_id: int,
    auth_email: str,
    auth_password: str,
    dry_run: bool = False,
):
    token = obtain_token(auth_email, auth_password)
    upload_files_in_directory_for_patch(
        directory_path, patch_id, token, dry_run=dry_run
    )


def obtain_token(email: str, password: str):
    user_data = {"email": email, "password": password}
    auth_response = requests.post(OBTAIN_TOKEN_URL, json=user_data)
    if auth_response.status_code not in (200, 201):
        raise AuthenticationFailedException(
            f"Obtaining token from mytrafficdata2.com failed ({auth_response.text})"
        )
    return auth_response.json()["access"]


def upload_files_in_directory_for_patch(
    directory_path: str, patch_id: int, token: str, dry_run: bool = False
):
    list_of_files = []
    for file_path in Path(directory_path).rglob("*.*"):
        if not file_path.is_file():
            continue
        match = serial_re.search(file_path.stem)
        if not match:
            continue
        serial = match.group()
        list_of_files.append(
            (
                serial,
                file_path,
            )
        )

    files_by_serial = OrderedDict(
        sorted(list_of_files, key=lambda x: int("".join(re.findall(r"\d+", x[0]))))
    )
    for index, (serial, file_path) in enumerate(files_by_serial.items(), start=1):
        url = UPLOAD_PATH_URL_TEMPLATE.format(serial=serial, patch_id=patch_id)
        print(f"Upload file `{file_path.name}` ({index}/{len(files_by_serial)})...")
        with open(file_path, "rb") as f:
            if not dry_run:
                response = requests.put(
                    url=url,
                    data=f.read(),
                    headers={
                        "Content-Type": "application/octet-stream",
                        "Authorization": f"Bearer {token}",
                        "Content-Disposition": f"attachment; filename={file_path.name}",
                    },
                )
                if response.status_code not in (200, 201, 204):
                    print(
                        f"Upload patch file `{file_path.name}` to `{url}` failed: `{response.text}`",
                        file=sys.stderr,
                    )
                else:
                    print(f"Patch file `{file_path.name}` uploaded successfully.")

    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        prog="MeasuringInstrumentPatchFilePublisher",
        description=(
            f"Upload measuring instrument patch files to mytrafficdata2.com.\n"
            f"For example: `{Path(__file__).stem} -d <path> -p1 -U sales@datacollect.com"
        ),
    )
    parser.add_argument(
        "-d",
        "--directory-path",
        help=(
            "Directory path containing path files. Each patch file should contain the "
            "measuring instrument serial it belongs to. For example: `ArgosUpdater_AG0000011.exe`."
        ),
        required=True,
    )
    parser.add_argument("-p", "--patch-id", required=True)
    parser.add_argument(
        "-U", "--email", help="E-Mail for authentication", required=True
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run the script in dry run mode without making any changes.",
    )

    _args = parser.parse_args()

    _password = getpass()
    try:
        main(
            _args.directory_path, _args.patch_id, _args.email, _password, _args.dry_run
        )
        sys.exit(0)
    except ApplicationException as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(-1)
