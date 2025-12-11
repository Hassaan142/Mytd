from unittest import mock

from cryptography.fernet import Fernet
from django.conf import settings
from django.core import management
from django.db import transaction
from rest_framework import status

from accounts.tests.factory import CustomerUserFactory
from measuring.models import ArgosInstrumentStatus
from measuring.tests.factory import MeasuringInstrumentFactory
from measuring.tests.test_views import MeasuringAPIClient
from measuring.utils.datastructures import ArgosMeasuringInstrumentOperationMode
from utils.encryption import generate_rsa_public_key_encoded
from utils.tests import APITestCase, TimescaleTestCase


class ScrubSensitiveFieldsTest(APITestCase):
    client_class = MeasuringAPIClient

    def setUp(self):
        # Generate a new encryption key
        self.encryption_key = Fernet.generate_key().decode()

        # Create a measuring instrument
        self.measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            set_up_provision=True,
        )

        # Create a user with proper permissions
        self.user = CustomerUserFactory(permissions=["can_provision_argos_instrument"])
        self.client.force_authenticate(self.user)

        # Provision the instrument and set sensitive data
        self.provision_kwargs = {
            "device_public_key": generate_rsa_public_key_encoded(),
            "jetpack_version": "jetpack version",
            "jetson_version": "jetson version",
            "system_user_password": "initial_password",
            "operation_mode": ArgosMeasuringInstrumentOperationMode.PERMANENT.value,
        }
        response = self.client.create_measuring_instrument_argos_provision(
            self.measuring_instrument.serial, **self.provision_kwargs
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Get the instrument status to check the initial state
        self.instrument_status = ArgosInstrumentStatus.objects.get(
            measuring_instrument=self.measuring_instrument
        )

    def test_scrub_sensitive_fields(self):
        """
        Test that the sensitive fields are scrubbed (replaced with random values).
        """
        # Ensure the password is stored correctly (auto-decrypted by model)
        self.assertEqual(
            self.instrument_status.system_user_password,
            self.provision_kwargs["system_user_password"],
        )

        # Scrub sensitive fields
        management.call_command("scrub_sensitive_fields")

        # Retrieve the instrument status again after scrubbing
        instrument_status_after_scrubbing = ArgosInstrumentStatus.objects.get(
            measuring_instrument=self.measuring_instrument
        )

        # Ensure that the value has been replaced with a random value (scrubbed)
        self.assertNotEqual(
            instrument_status_after_scrubbing.system_user_password,
            self.provision_kwargs["system_user_password"],
        )
        self.assertEqual(
            instrument_status_after_scrubbing.system_user_password,
            settings.SENSITIVE_DATA_REPLACEMENT,
        )


class RotateKeyTest(TimescaleTestCase):
    client_class = MeasuringAPIClient

    def setUp(self):
        operation_mode = ArgosMeasuringInstrumentOperationMode.PERMANENT.value

        # Create a measuring instrument
        self.measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            set_up_provision=True,
        )

        # Create a user with proper permissions
        self.user = CustomerUserFactory(permissions=["can_provision_argos_instrument"])
        self.client.force_authenticate(self.user)

        # Provision arguments
        self.provision_kwargs = {
            "device_public_key": generate_rsa_public_key_encoded(),
            "jetpack_version": "jetpack version",
            "jetson_version": "jetson version",
            "system_user_password": "system_user_password_xyz",
            "operation_mode": operation_mode,
        }

        # Provision the measuring instrument
        response = self.client.create_measuring_instrument_argos_provision(
            self.measuring_instrument.serial, **self.provision_kwargs
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    @mock.patch(
        "django.core.management.utils.get_random_secret_key",
        return_value="xl0zsebsuq01$^ve5t59uu9q4qdq*k+yy^!*9cxo^it15zznz$",
    )
    def test_key_rotation_and_data_integrity(self, mock_get_randon_secret_key):
        """
        Test that the ArgosInstrumentStatus is created and encrypted correctly,
        and verify data integrity after key rotation.
        """
        with transaction.atomic():
            try:
                instrument_status = ArgosInstrumentStatus.objects.get(
                    measuring_instrument=self.measuring_instrument,
                    jetpack_version=self.provision_kwargs["jetpack_version"],
                    jetson_version=self.provision_kwargs["jetson_version"],
                    operation_mode=self.provision_kwargs["operation_mode"],
                )
            except ArgosInstrumentStatus.DoesNotExist:
                self.fail("ArgosInstrumentStatus was not created during provisioning.")

            # Ensure that the password is stored correctly (auto-decrypted by model)
            self.assertEqual(
                instrument_status.system_user_password,
                self.provision_kwargs["system_user_password"],
            )

            # Rotate encryption keys
            management.call_command("rotate_cryptographic_key")

            mock_get_randon_secret_key.assert_called_once()

            instrument_status_after_rotation = ArgosInstrumentStatus.objects.get(
                measuring_instrument=self.measuring_instrument
            )
            self.assertEqual(
                instrument_status_after_rotation.system_user_password,
                self.provision_kwargs["system_user_password"],
            )
