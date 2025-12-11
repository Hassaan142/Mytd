from django.apps import apps
from django.core.management import CommandError
from django.core.management.base import BaseCommand
from django.core.management.utils import get_random_secret_key
from django.db import models, transaction
from django_cryptography.conf import CryptographyConf
from django_cryptography.core.signing import FernetSigner
from django_cryptography.fields import EncryptedMixin
from django_cryptography.typing import Signer
from django_cryptography.utils.crypto import FernetBytes


def rotate_encrypted_fields(
    instance: models.Model,
    encrypted_fields: list[EncryptedMixin],
    derived_key: bytes,
    signer: Signer | FernetSigner,
):
    """
    Rotate cryptographic key for encrypted fields of an instance.

    :param instance: The model instance whose fields need key rotation.
    :param encrypted_fields: List of encrypted fields.
    :param derived_key: The new cryptographic key.
    :param signer: Fernet signer object for encryption.
    """

    for field in encrypted_fields:
        decrypted_value = getattr(instance, field.name, None)
        if decrypted_value:
            # Update the encryption key for the field
            field._fernet = FernetBytes(derived_key, signer=signer)
            encrypted_value = field.to_python(decrypted_value)
            setattr(instance, field.name, encrypted_value)


def rotate_keys_for_model(
    model_class: type[models.Model], derived_key: bytes, signer: FernetSigner
):
    """
    Rotate cryptographic keys for all encrypted fields in a model.

    :param model_class: The Django model whose fields need key rotation.
    :param derived_key: The new cryptographic key.
    :param signer: signer object for encryption.
    """
    encrypted_fields: list[EncryptedMixin] = [
        field
        for field in model_class._meta.get_fields()
        if issubclass(field.__class__, EncryptedMixin)
    ]

    if not encrypted_fields:
        return

    model_instances = model_class.objects.all()
    [
        rotate_encrypted_fields(instance, encrypted_fields, derived_key, signer)
        for instance in model_instances
    ]
    model_class.objects.bulk_update(
        model_instances, [field.name for field in encrypted_fields]
    )


class Command(BaseCommand):
    help = (
        "Rotate cryptographic keys for all encrypted fields using "
        "django_cryptography.fields.EncryptedMixin"
    )

    def handle(self, *args, **kwargs):
        """
        Rotate cryptographic keys for all encrypted fields in all models.
        """
        try:
            with transaction.atomic():
                new_secret_key = get_random_secret_key()
                signer = FernetSigner(key=new_secret_key)

                # Update cryptography settings
                cryptography_config = CryptographyConf()
                cryptography_config.configured_data["KEY"] = new_secret_key
                cryptography_config.configure()

                # Rotate keys for all models with encrypted fields
                [
                    rotate_keys_for_model(
                        model_class, cryptography_config.configured_data["KEY"], signer
                    )
                    for model_class in apps.get_models()
                ]

                self.stdout.write(
                    self.style.SUCCESS(
                        f"Keys rotated successfully. New Key:\n{new_secret_key}"
                    )
                )

        except Exception as e:
            raise CommandError(f"Error rotating keys: {e}")
