#!/usr/bin/env python3
import argparse
import json
import sys
import typing
from getpass import getpass
from urllib.parse import urljoin

import requests
from typing import List, Dict

OBTAIN_TOKEN_ENDPOINT_URL_PATH = "/v1/accounts/token/"
MEASURING_INSTRUMENTS_ENDPOINT_URL_PATH = (
    "/v1/measuring/measuring-instruments/?instrument_type=argos"
)


def get_token(base_url: str, username: str, password: str, verify: bool = False) -> str:
    url = urljoin(base_url, OBTAIN_TOKEN_ENDPOINT_URL_PATH)
    auth_response = requests.post(
        url,
        json={"email": username, "password": password},
        verify=verify,
    )

    if auth_response.status_code not in (200, 201):
        sys.exit("Could not authenticate user with the email and password provided.")

    auth_token = auth_response.json()["access"]
    return auth_token


def get_instruments(base_url: str, token: str, verify: bool = False) -> List[Dict]:
    url = urljoin(base_url, MEASURING_INSTRUMENTS_ENDPOINT_URL_PATH)
    headers = {"Authorization": f"Bearer {token}"}
    response = requests.get(url, headers=headers, verify=verify)
    response.raise_for_status()
    return response.json()


def get_patch(
    patch_url: str, token: str, patch_level: int, verify: bool = False
) -> Dict:
    headers = {"Authorization": f"Bearer {token}"}
    response = requests.get(
        patch_url, headers=headers, params={"patch__level": patch_level}, verify=verify
    )
    response.raise_for_status()
    return response.json()


def get_patch_data(
    patch_level: int, base_url: str, token: str, verify: bool = False
) -> typing.Sequence[Dict]:
    output_data = []

    for instrument in get_instruments(base_url, token, verify):
        serial = instrument["serial"]
        patch_data = get_patch(instrument["patches"], token, patch_level, verify)

        if not patch_data:
            continue
        if len(patch_data) > 1:
            sys.exit(
                f"Ambiguous data. Too many patches returned for instrument {serial}."
            )

        instrument_patch_data = {
            "serial": serial,
            "configurationData": patch_data[0]["configurationData"],
            "systemUserPasswords": patch_data[0]["systemUserPasswords"],
        }
        output_data.append(instrument_patch_data)

    return output_data


def main():
    parser = argparse.ArgumentParser(
        description="Retrieve patch data for argos devices from mytd2."
    )
    parser.add_argument("--patch-level", "-l", type=int, required=True)
    parser.add_argument(
        "--base-url",
        type=str,
        default="https://api.mytrafficdata2.com",
        help="Base URL",
    )
    parser.add_argument(
        "--disable-ssl-verification",
        action="store_true",
        help="Disable SSL certificate verification",
    )
    parser.add_argument("--output", "-o", type=str, help="Output file path")
    args = parser.parse_args()
    patch_level, base_url, verify, output_path = (
        args.patch_level,
        args.base_url,
        not args.disable_ssl_verification,
        args.output,
    )

    username = input("Enter username: ")
    password = getpass("Enter password: ")

    token = get_token(base_url, username, password, verify)

    output_file = sys.stdout if not output_path else open(output_path, "w")
    patch_data = get_patch_data(patch_level, base_url, token, verify)
    output_data = json.dumps(patch_data, indent=4)
    print(output_data, file=output_file)
    output_file.close()


if __name__ == "__main__":
    main()
