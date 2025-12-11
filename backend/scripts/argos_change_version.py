#!/usr/bin/env python3

import argparse
import re
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from getpass import getpass
from urllib.parse import urljoin, urlparse
import keyring
import requests
import json

KEYRING_APP_NAME = "DeviceUpdater"
UPDATE_VERSION_ENDPOINT_URL_PATH = "/v1/measuring/measuring-instruments/{serial}/"
OBTAIN_TOKEN_ENDPOINT_URL_PATH = "/v1/accounts/token/"


@dataclass
class KeyringCredentials:
    username: str
    password: str


@contextmanager
def keyring_manage_credentials(realm: str):
    update_keyring = False
    username = keyring.get_password(KEYRING_APP_NAME, f"{realm}_username")
    password = keyring.get_password(KEYRING_APP_NAME, f"{realm}_password")
    if username and password:
        print(f"Username and password ({realm}) found in keyring.")
    else:
        username = input(f"Enter username ({realm}): ")
        password = getpass(f"Enter password ({realm}): ")
        update_keyring = True

    yield KeyringCredentials(username, password)

    if update_keyring:
        # Save username and password to keyring
        keyring.set_password(KEYRING_APP_NAME, f"{realm}_username", username)
        keyring.set_password(KEYRING_APP_NAME, f"{realm}_password", password)


def update_device_version(serial, version, base_url, auth_token, verify):
    update_url = urljoin(
        base_url, UPDATE_VERSION_ENDPOINT_URL_PATH.format(serial=serial)
    )

    if not version.startswith("v"):
        version = "v" + version

    payload = {"version": version, "serial": serial, "instrumentType": "argos"}

    headers = {
        "Authorization": f"Bearer {auth_token}",
        "Content-Type": "application/json",
    }

    response = requests.put(
        update_url,
        headers=headers,
        data=json.dumps(payload),
        verify=verify,
    )

    if response.status_code == 200:
        print(f"Serial {serial}: {json.dumps(response.json(), indent=4)}")
    else:
        print(
            f"Error updating serial {serial}. Status code: {response.status_code} ({response.json()})"
        )


def validate_version(version):
    version_pattern = re.compile(r'^v?\d+\.\d+\.\d+$')
    if not version_pattern.match(version):
        raise argparse.ArgumentTypeError(
            f"Invalid version format: '{version}'. Expected format is X.Y.Z (e.g., 1.0.0)."
        )
    return version


def main():
    parser = argparse.ArgumentParser(
        description="Update the version for one or more devices"
    )
    parser.add_argument("serials", nargs="+", type=str, help="Device serial number(s)")
    parser.add_argument("version", type=validate_version, help="Version to update the device(s) to")
    parser.add_argument(
        "--base-url",
        type=str,
        default="https://api.mytrafficdata2.com",
        help="Base URL of mytrafficdata2",
    )
    parser.add_argument(
        "--disable-ssl-verification",
        action="store_true",
        help="Disable SSL certificate verification",
    )

    args = parser.parse_args()
    serials, version, base_url, verify = (
        args.serials,
        args.version,
        args.base_url,
        not args.disable_ssl_verification,
    )

    obtain_token_url = urljoin(base_url, OBTAIN_TOKEN_ENDPOINT_URL_PATH)

    with keyring_manage_credentials(
        f"app-{urlparse(args.base_url).netloc.replace('.', '_')}"
    ) as creds:
        auth_response = requests.post(
            obtain_token_url,
            json={"email": creds.username, "password": creds.password},
            verify=verify,
        )

        if auth_response.status_code not in (200, 201):
            sys.exit("Could not authenticate user with the provided credentials.")

        auth_token = auth_response.json()["access"]

    for serial in serials:
        update_device_version(serial, version, base_url, auth_token, verify)


if __name__ == "__main__":
    main()
