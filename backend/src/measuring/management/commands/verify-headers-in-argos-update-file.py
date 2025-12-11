import json
from django.core.management.base import BaseCommand, CommandError

from measuring.importing.argos import (
    ArgosMeasuringInstrumentUpdateFileParser,
    ArgosMeasuringInstrumentUpdateEnvelope,
)
from measuring.importing.base import ParserError
from measuring.models import MeasuringInstrument
from measuring.utils.argos.encryption import decrypt_and_verify_data


class Command(BaseCommand):
    help = (
        "Decrypt key from an update file header.\n"
        "Will need to import the update argos file and the private key file for the measuring instrument into the container.\n"
        "Note: default_test_device_key is situated in: `backend/api_collection/data/default_test_device_key`\n"
        "Example: `./manage.py verify-headers-in-argos-update-file /testing/argos_update_v1.0__42_v1.6.8.argos /testing/default_test_device_key`\n"
        "Example: `./manage.py verify-headers-in-argos-update-file /code/dev-doc/argos_update_v100.4.2__42_api_test_v1.6.9.argos /code/dev-doc/default_test_device_key`\n"
    )
    requires_migrations_checks = False
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument(
            "argos_filepath", type=str, help="Absolute path to the argos file"
        )
        parser.add_argument(
            "private_key_file_path",
            type=str,
            help="Path to private key file for the measuring instrument",
        )

    def handle(self, *args, **options):
        argos_filepath = options.get("argos_filepath")
        private_key_file_path = options.get("private_key_file_path")

        with open(argos_filepath, "rb") as f:
            try:
                envelope: ArgosMeasuringInstrumentUpdateEnvelope = (
                    ArgosMeasuringInstrumentUpdateFileParser.parse_envelope(f)
                )
            except ParserError as exc:
                raise CommandError(f"File could not be parsed: {exc}")

        # Get instrument
        instrument: MeasuringInstrument = MeasuringInstrument.objects.filter(
            serial=envelope.serial
        ).first()
        if not instrument:
            raise CommandError(
                f"Instrument with the serial {envelope.serial} not found."
            )

        str_private_key = open(private_key_file_path, "r").read()
        str_public_key = instrument.server_public_key
        if not str_private_key:
            raise CommandError(
                f"Could not find device private key. Check the file in the path provided."
            )
        if not str_public_key:
            raise CommandError(
                f"Server public key not found. Did you forget to provision the device?"
            )

        # Decrypt data
        decrypted_key_content = decrypt_and_verify_data(
            b64_data=envelope.key,
            b64_signature=envelope.signature,
            str_public_key=str_public_key,
            str_private_key=str_private_key,
        )

        self.stdout.write(
            "Key and signature verified. Password is:", self.style.SUCCESS
        )
        self.stdout.write(decrypted_key_content, self.style.SUCCESS)
