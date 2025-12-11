#!/usr/bin/env python3

import argparse
import string
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from getpass import getpass
from urllib.parse import urljoin, urlparse

import keyring as keyring
import random
import requests
import json
from Crypto.PublicKey import RSA
from OpenSSL import crypto


KEYRING_APP_NAME = "ArgosProvision"
PROVISION_ENDPOINT_URL_PATH = (
    "/v1/measuring/measuring-instruments/{serial}/provision/argos/"
)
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


def generate_rsa_key():
    key = RSA.generate(2048)
    return key.publickey().export_key()


def generate_csr():
    pkey = crypto.PKey()
    pkey.generate_key(crypto.TYPE_RSA, 2048)
    req = crypto.X509Req()
    subj = req.get_subject()
    subj.C = "DE"
    subj.ST = "CA"
    subj.L = "Kerpen"
    subj.O = "DataCollect"
    subj.CN = "AWS IoT Certificate"
    req.set_pubkey(pkey)
    req.sign(pkey, "sha256")
    return crypto.dump_certificate_request(crypto.FILETYPE_PEM, req)


def generate_password(length=16):
    characters = string.ascii_letters
    return "".join(random.choice(characters) for i in range(length))


def main():
    parser = argparse.ArgumentParser(description="Provision an ARGOS device serial")
    parser.add_argument("serial", type=str, help="Serial number")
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
    parser.add_argument(
        "--operation-mode",
        type=str,
        choices=[
            "mobile",
            "mobile_online",
            "permanent",
            "near-realtime",
            "mobile_lte_mytd",
        ],
        default="mobile",
        help="Select the mode of operation.",
    )

    args = parser.parse_args()
    serial, base_url, verify, operation_mode = (
        args.serial,
        args.base_url,
        not args.disable_ssl_verification,
        args.operation_mode,
    )

    obtain_token_url = urljoin(base_url, OBTAIN_TOKEN_ENDPOINT_URL_PATH)
    provision_url = urljoin(base_url, PROVISION_ENDPOINT_URL_PATH)

    with keyring_manage_credentials(
        f"mytd2-{urlparse(args.base_url).netloc.replace('.', '_')}"
    ) as creds:
        auth_response = requests.post(
            obtain_token_url,
            json={"email": creds.username, "password": creds.password},
            verify=verify,
        )

        if auth_response.status_code not in (200, 201):
            sys.exit(
                "Could not authenticate user with the email and password provided."
            )

        auth_token = auth_response.json()["access"]

    payload = {
        "device_public_key": generate_rsa_key().decode(),
        "jetpack_version": "0.0.0",
        "jetson_version": "0.0.0",
        "system_user_password": generate_password(),
        "operation_mode": operation_mode,
    }

    if operation_mode in ["near-realtime", "mobile_lte_mytd"]:
        payload["csr"] = generate_csr().decode()

    headers = {
        "Authorization": f"Bearer {auth_token}",
        "Content-Type": "application/json",
    }

    response = requests.put(
        provision_url.format(serial=serial),
        headers=headers,
        data=json.dumps(payload),
        verify=verify,
    )

    if response.status_code == 200:
        print(json.dumps(response.json(), indent=4, default=str))
    else:
        print(
            f"Error sending data. Status code: {response.status_code} ({response.json()})"
        )


if __name__ == "__main__":
    main()
