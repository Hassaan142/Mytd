#!/usr/bin/env python3

import argparse
import sys
from getpass import getpass
from urllib.parse import urljoin

import requests


OBTAIN_TOKEN_ENDPOINT_URL_PATH = "/v1/accounts/token/"


def get_update(base_url, auth_token, version, verify=True):
    url = f"{base_url}/system/updates/{version}/"
    headers = {
        'Authorization': f'Bearer {auth_token}',
        'Accept': 'application/json'
    }
    response = requests.get(url, headers=headers, verify=verify)
    try:
        response.raise_for_status()
        return response.json()['version']
    except requests.exceptions.HTTPError as err:
        if response.status_code == 404:
            print("Update not found.")
            return None
        else:
            print(f"HTTP error occurred: {err}")
            print(f"Response content: {response.content}")
            raise
    except ValueError as err:
        print(f"JSON decode error: {err}")
        print(f"Response content: {response.content}")
        raise


def create_update(
    base_url, auth_token, version, instrument_type, version_expr, description, verify=True
):
    url = f"{base_url}/v1/system/updates/{version}/"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {auth_token}",
    }
    data = {
        "instrumentType": instrument_type,
        "versionExpr": version_expr,
        "description": description,
    }
    response = requests.put(url, headers=headers, json=data, verify=verify)
    if response.status_code in (200, 201):
        return response.json()["version"]
    else:
        print(response.json())
        response.raise_for_status()


def update_update(
    base_url,
    auth_token,
    version,
    file_path,
    verify=True
):
    url = f"{base_url}/v1/system/updates/{version}/"
    headers = {"Authorization": f"Bearer {auth_token}", "Accept": "application/json"}
    files = {
        "file": ("argos_update.zip", open(file_path, "rb"), "application/zip")
    }
    response = requests.patch(url, headers=headers, files=files, verify=verify)
    if response.status_code == 200:
        print("Update updated partially")
    else:
        print(response.json())
        response.raise_for_status()


def allocate_update(base_url, auth_token, version, measuring_instrument_ids, verify=True):
    url = f"{base_url}/v1/system/updates/{version}/allocate-for-instruments/"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {auth_token}",
    }

    data = {"measuring_instrument_ids": measuring_instrument_ids}
    response = requests.post(url, headers=headers, json=data, verify=verify)
    if response.status_code == 204:
        print("Update object allocated to instrument(s)")
    else:
        print(response.json())
        response.raise_for_status()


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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=(
                "Upload an update file to mytd2 and optionally allocate for provided measuring instruments.\n"
                "Example: ./upload_measuring_instrument_update.py --base-url https://api.mytrafficdata2.dcdev "
                "--disable-ssl-verification --file-path=../api_collection/data/argos_update.zip --version=6.9.0 "
                "--version-expr=\"==6.8.0\" --allocate-for 42 42_test"
        )
    )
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
    parser.add_argument("--version", help="The version of the update.")
    parser.add_argument("--version-expr", help="The version expression for the update.")
    parser.add_argument(
        "--instrument-type",
        default="argos",
        help="The type of the instrument (default: argos).",
    )
    parser.add_argument(
        "--description",
        default="Test update",
        help="The description of the update (default: Test update).",
    )
    parser.add_argument(
        "--file-path",
        help="The path to the file to be uploaded (default: ./data/argos_update.zip).",
    )
    parser.add_argument(
        "--allocate-for",
        nargs="+",
        help="The measuring instrument IDs to allocate the update for.",
    )

    args = parser.parse_args()

    username = input("Enter username: ")
    password = getpass("Enter password: ")

    token = get_token(
        args.base_url, username, password, not args.disable_ssl_verification
    )

    try:
        _version = get_update(args.base_url, token, args.version, not args.disable_ssl_verification)
        if not _version:
            _version = create_update(
                args.base_url,
                token,
                args.version,
                args.instrument_type,
                args.version_expr,
                args.description,
                not args.disable_ssl_verification,
            )
        if args.file_path:
            update_update(
                args.base_url,
                token,
                _version,
                args.file_path,
                not args.disable_ssl_verification,
            )

        if args.allocate_for:
            allocate_update(
                args.base_url,
                token,
                _version,
                args.allocate_for,
                not args.disable_ssl_verification,
            )
    except Exception as e:
        print(f"An error occurred: {e}")
