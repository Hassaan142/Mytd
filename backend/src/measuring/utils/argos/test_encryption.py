# -*- coding: utf-8 -*-
import base64

from django.test import TestCase

from measuring.utils.argos.encryption import decrypt_data_from_device, ArgosDecryptException, ArgosSignatureException, \
    ArgosBase64DecodeException, encrypt_and_sign_data
from utils.encryption import generate_private_public_key_pair_encoded, generate_rsa_public_key_encoded


class ArgosEncryptionTest(TestCase):

    def setUp(self):
        self.device_private_key, self.device_public_key = generate_private_public_key_pair_encoded()
        self.server_private_key, self.server_public_key = generate_private_public_key_pair_encoded()
        self.encrypted_data, self.signature = encrypt_and_sign_data(
            'strong_zip_password',
            str_public_key=self.server_public_key,
            str_private_key=self.device_private_key
        )

    def test_decrypt_data_from_device(self):
        self.assertEqual(
            decrypt_data_from_device(
                self.encrypted_data,
                self.signature,
                server_private_key=self.server_private_key,
                device_public_key=self.device_public_key
            ),
            'strong_zip_password'
        )

    def test_decrypt_data_from_device_raises_when_device_public_is_wrong(self):
        with self.assertRaises(ArgosDecryptException):
            decrypt_data_from_device(
                self.encrypted_data,
                self.signature,
                server_private_key=self.server_private_key,
                device_public_key=generate_rsa_public_key_encoded()
            )

    def test_decrypt_data_from_device_raises_when_signature_is_wrong(self):
        with self.assertRaises(ArgosSignatureException):
            decrypt_data_from_device(
                self.encrypted_data,
                base64.b64encode(b'wrong_signature').decode('utf-8'),
                server_private_key=self.server_private_key,
                device_public_key=self.device_public_key
            )

    def test_decrypt_data_from_device_raises_when_data_is_not_b64encoded(self):
        with self.assertRaises(ArgosBase64DecodeException):
            decrypt_data_from_device(
                base64.b64decode(self.encrypted_data),
                self.signature,
                server_private_key=self.server_private_key,
                device_public_key=self.device_public_key
            )