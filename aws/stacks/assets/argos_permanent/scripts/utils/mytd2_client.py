import enum
import json
import secrets
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from getpass import getpass
from urllib.parse import urljoin

import keyring
import requests


# Copy of: measuring.utils.datastructures.ArgosMeasuringInstrumentOperationMode
class ArgosOperationMode(enum.Enum):
    """Must be in sync with measuring.models.ARGOS_OPERATION_MODE_CHOICES"""

    MOBILE = "mobile"
    MOBILE_ONLINE = "mobile_online"
    PERMANENT = "permanent"
    NEAR_REAL_TIME = "near-realtime"
    MOBILE_LTE_MYTD = "mobile_lte_mytd"


@dataclass
class KeyringCredentials:
    username: str
    password: str


@contextmanager
def keyring_manage_credentials(
    realm: str,
    app_name: str,
    default_username: str = None,
    default_password: str = None,
):
    update_keyring = False
    username = keyring.get_password(app_name, f"{realm}_username") or default_username
    password = keyring.get_password(app_name, f"{realm}_password") or default_password
    if default_password and default_username:
        print(f"Using test username and password ({realm}).")
    elif username and password:
        print(f"Username and password ({realm}) found in keyring.")
    else:
        username = input(f"Enter username ({realm}): ")
        password = getpass(f"Enter password ({realm}): ")
        update_keyring = True

    yield KeyringCredentials(username, password)

    if update_keyring:
        # Save username and password to keyring
        keyring.set_password(app_name, f"{realm}_username", username)
        keyring.set_password(app_name, f"{realm}_password", password)


class Mytd2Client:
    _keyring_app_name = "ArgosProvision"
    _base_url: str
    _environment: str
    _verify_ssl: bool = True

    _test_username: str = None
    _test_password: str = None
    _auth_token: str

    # Paths
    _provision_endpoint: str = (
        "/v1/measuring/measuring-instruments/{serial}/provision/argos/"
    )
    _obtain_token_endpoint: str = "/v1/accounts/token/"

    def __init__(
        self, base_url, environment: str = "dev", use_test_credentials: bool = False
    ):
        self._base_url = base_url
        self._environment = environment
        if use_test_credentials:
            self._test_username = "sales@datacollect.com"
            self._test_password = "datacollect"

    @property
    def authenticated(self) -> bool:
        return bool(self._auth_token)

    def login(self):
        obtain_token_url = urljoin(self._base_url, self._obtain_token_endpoint)
        with keyring_manage_credentials(
            f"mytd2-{self._environment}",
            app_name=self._keyring_app_name,
            default_username=self._test_username,
            default_password=self._test_password,
        ) as creds:
            auth_response = requests.post(
                obtain_token_url,
                json={"email": creds.username, "password": creds.password},
                verify=self._verify_ssl,
            )

            if auth_response.status_code not in (200, 201):
                sys.exit(
                    "Could not authenticate user with the email and password provided."
                )
            self._auth_token = auth_response.json()["access"]

    def _generate_password(self):
        return secrets.token_urlsafe(nbytes=16)

    def provision_device(
        self,
        device_serial: str,
        public_key_pem: str,
        csr_pem: str = None,
        operation_mode: ArgosOperationMode = ArgosOperationMode.MOBILE,
    ):
        provision_url = urljoin(self._base_url, self._provision_endpoint)

        payload = {
            "device_public_key": public_key_pem,
            "jetpack_version": "0.0.0",
            "jetson_version": "0.0.0",
            "system_user_password": self._generate_password(),
            "operation_mode": operation_mode.value,
        }

        operation_modes_needing_csr = [
            ArgosOperationMode.NEAR_REAL_TIME,
            ArgosOperationMode.MOBILE_LTE_MYTD,
            ArgosOperationMode.PERMANENT,
        ]
        if operation_mode in operation_modes_needing_csr:
            if not csr_pem:
                raise Exception(
                    "CSR must be defined for operation modes: {}".format(
                        " ".join(
                            [f"'{mode.value}'" for mode in operation_modes_needing_csr]
                        )
                    )
                )
            payload["csr"] = csr_pem

        headers = {
            "Authorization": f"Bearer {self._auth_token}",
            "Content-Type": "application/json",
        }

        response = requests.put(
            provision_url.format(serial=device_serial),
            headers=headers,
            data=json.dumps(payload),
            verify=self._verify_ssl,
        )

        if response.status_code == 200:
            return response.json()
        else:
            raise Exception(
                f"Error sending data. Status code: {response.status_code} ({response.text})"
            )


