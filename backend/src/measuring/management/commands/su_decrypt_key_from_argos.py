import json
import os.path
from getpass import getpass

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.urls import reverse

from measuring.importing.argos import ArgosMeasurementFileParser
from measuring.importing.base import ParserError


class Command(BaseCommand):
    help = (
        "Decrypt key from an argos file header.\n"
        "Examples:\n"
        "`./manage.py su_decrypt_key_from_argos /testing/Kreisverkehr.argos sales@datacollect.com`\n"
        "`DOMAIN=mytrafficdata2.com ./manage.py su_decrypt_key_from_argos /testing/Kreisverkehr.argos sales@datacollect.com`"
    )
    requires_migrations_checks = False
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument(
            "abs_file_path", type=str, help="Absolute path to the argos file"
        )
        parser.add_argument(
            "user_email", type=str, help="Username to authenticate to run this command"
        )
        parser.add_argument(
            "--disable-ssl-verification",
            action="store_true",
            help="Disable SSL certificate verification",
        )

    def handle(self, *args, **options):
        argos_file = options.get("abs_file_path", None)
        user_email = options.get("user_email", None)
        verify = not options.get("disable_ssl_verification", False)

        # Get password
        user_password = getpass(f"Enter password (for {user_email}):")

        # Authenticate user
        base_url = f"https://api.{settings.DOMAIN}"
        obtain_jwt_token_url = reverse("v1:accounts:token-obtain-pair")

        user_data = {"email": user_email, "password": user_password}

        auth_response = requests.post(
            f"{base_url}{obtain_jwt_token_url}", json=user_data, verify=verify
        )
        if auth_response.status_code not in (200, 201):
            raise CommandError(
                "Could not authenticate user with the email and password provided."
            )

        # Extract token
        auth_token = auth_response.json()["access"]

        # Check if file exists
        if not os.path.exists(argos_file):
            raise CommandError(f'File does not exist at path:"{argos_file}".')

        # Parse file header
        envelope = None
        with open(argos_file, "rb") as f:
            try:
                envelope = ArgosMeasurementFileParser.parse_envelope(f).envelope
            except ParserError as exc:
                raise CommandError(
                    f"File could not be parsed: {exc}"
                )

        if (
            envelope is None
            or not envelope.key
            or not envelope.signature
            or not envelope.serial
        ):
            raise CommandError(
                "File parsing must have failed. Header is missing some information. Check logs for more information."
            )

        # Make decrypt final api call
        argos_decrypt_call_headers = {"Authorization": f"Bearer {auth_token}"}
        argos_decrypt_call_data = {
            "key": envelope.key,
            "signature": envelope.signature,
        }

        decrypt_data_url = reverse(
            "v1:measuring:measuring-instrument-detail",
            kwargs={"serial": envelope.serial},
        )
        decrypt_response = requests.post(
            f"{base_url}{decrypt_data_url}su-decrypt-key/",
            json=argos_decrypt_call_data,
            headers=argos_decrypt_call_headers,
            verify=verify
        )

        if decrypt_response.status_code != 200:
            raise CommandError(
                f"error - key could not be decrypted: {decrypt_response.text}"
            )

        decrypted_key_content = decrypt_response.json()

        self.stdout.write(json.dumps(decrypted_key_content, indent=4))
