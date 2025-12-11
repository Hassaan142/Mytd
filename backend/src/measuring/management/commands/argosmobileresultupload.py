from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from tusclient import client

from pathlib import Path
import sys

from urllib.parse import urlparse

from measuring.models import MeasuringInstrument
from utils.argos import client as argos_client
from utils.encryption import generate_private_public_key_pair_encoded


TUS_UPLOAD_CHUNK_SIZE = 500000
TUS_FILE_UPLOAD_MAX_RETRIES = 3


class Command(BaseCommand):
    help = (
        "Communicates with TUS server with device authentication. "
        "Example call for local development: "
        "python manage.py argosmobileresultupload measuring/importing/tests/mauspfad.argos 42 \
            --generate-local-key-pair \
            --no-input \
            --disable-ssl-verification"
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "file_path", type=str, help="Path to the file that should be uploaded"
        )
        parser.add_argument("serial", type=str, help="Serial number of the device")

        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument(
            "--private-key", type=str, help="Path to the private key file in PEM format"
        )
        group.add_argument(
            "--generate-local-key-pair",
            action="store_true",
            help="Generates a new key pair, overwriting the existing device public key in the database",
        )
        parser.add_argument(
            "--no-input",
            action="store_true",
            help="Run the command without any interactive prompts",
        )
        parser.add_argument(
            "--disable-ssl-verification",
            action="store_true",
            help="Disable SSL certificate verification",
        )

    def handle(self, *args, **options):
        file_path = options["file_path"]
        serial = options["serial"]
        private_key_path = options["private_key"]
        generate_local_key_pair = options["generate_local_key_pair"]
        no_input = options["no_input"]
        disable_ssl_verification = options["disable_ssl_verification"]

        try:
            instrument = MeasuringInstrument.objects.get(serial=serial)
        except MeasuringInstrument.DoesNotExist:
            raise CommandError(
                f"Measuring instrument with serial {serial} does not exist."
            )

        if generate_local_key_pair:
            self.stdout.write(
                self.style.WARNING(
                    "--generate-key-pair provided. "
                    "This will overwrite the device public key in the local database. "
                    "This will only make sense when addressing the local TuS server in development. "
                    "If you like to upload the file to a different environment (like testing or production) "
                    "please provide the corresponding private device key for this environment via --private-key."
                )
            )

            if not no_input:
                try:
                    input(
                        "Press Enter to continue and overwrite the device public key "
                        "in the local database or Ctrl-C to abort..."
                    )
                except KeyboardInterrupt:
                    self.stdout.write(
                        self.style.ERROR("Operation aborted by the user.")
                    )
                    sys.exit(1)

            self.stdout.write(
                "Generating a new key pair and updating the device public key in the database..."
            )
            (
                device_private_key,
                device_public_key,
            ) = generate_private_public_key_pair_encoded()
            instrument.device_public_key = device_public_key
            instrument.save()

        elif private_key_path:
            if not Path(private_key_path).is_file():
                raise CommandError(
                    f"Private key file {private_key_path} does not exist."
                )

            # Load the private key from the given path
            with open(private_key_path, "r") as key_file:
                device_private_key = key_file.read()

        url = f"https://tus.{settings.DOMAIN}/files"
        parsed_url = urlparse(url)
        headers = argos_client.get_signed_headers(
            serial=serial,
            device_private_key=device_private_key,
            host=parsed_url.hostname,
            uri=parsed_url.path,
            method="POST",
        )
        tus_client = client.TusClient(
            f"https://tus.{settings.DOMAIN}/files", headers=headers
        )
        uploader = tus_client.uploader(
            file_path=file_path,
            chunk_size=int(TUS_UPLOAD_CHUNK_SIZE),
            retries=TUS_FILE_UPLOAD_MAX_RETRIES,
            verify_tls_cert=not disable_ssl_verification,
        )
        uploader.upload()
