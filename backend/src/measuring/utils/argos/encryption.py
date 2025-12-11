# -*- coding: utf-8 -*-

from __future__ import annotations

import base64
import binascii
import io

import typing
from Crypto.Cipher import PKCS1_OAEP, AES
from Crypto.Hash import SHA256
from Crypto.PublicKey import RSA
from Crypto.PublicKey.RSA import RsaKey
from Crypto.Random import get_random_bytes
from Crypto.Signature import pss


class ArgosDecryptException(Exception):
    """Base exception for decrypting"""


class ArgosBase64DecodeException(ArgosDecryptException):
    """Exception when base64 decode fails."""


class ArgosSignatureException(ArgosDecryptException):
    """Exception when signature is not authentic."""


class ArgosInvalidHeadersException(ArgosDecryptException):
    """Exception when decrypted headers does not match plain headers."""


def encrypt_and_sign_data(
    data: str, str_public_key: str, str_private_key: str
) -> typing.Tuple[str, str]:
    encoded_data = data.encode("utf-8")

    public_key = RSA.importKey(str_public_key)
    private_key = RSA.import_key(str_private_key)

    digest = SHA256.new(encoded_data)
    signature = pss.new(private_key).sign(digest)
    session_key = get_random_bytes(16)

    # Encrypt the session key with the public RSA key
    cipher = PKCS1_OAEP.new(public_key)
    enc_session_key = cipher.encrypt(session_key)
    # Encrypt the data with the AES session key
    cipher_aes = AES.new(session_key, AES.MODE_EAX)
    ciphertext, tag = cipher_aes.encrypt_and_digest(encoded_data)

    encrypted_msg = enc_session_key + cipher_aes.nonce + tag + ciphertext

    b64_signature = base64.b64encode(signature).decode("utf-8")
    b64_encrypted_msg = base64.b64encode(encrypted_msg).decode("utf-8")

    return b64_encrypted_msg, b64_signature


def decrypt_and_verify_data(
    b64_data: str, b64_signature: str, str_public_key: str, str_private_key: str
) -> str:

    try:
        encrypted_data = io.BytesIO(base64.b64decode(b64_data, validate=True))
        signature = base64.b64decode(b64_signature)
    except binascii.Error as exc:
        raise ArgosBase64DecodeException(exc)

    public_key = RSA.importKey(str_public_key)
    private_key = RSA.import_key(str_private_key)

    enc_session_key, nonce, tag, ciphertext = [
        encrypted_data.read(x) for x in (private_key.size_in_bytes(), 16, 16, -1)
    ]

    # Decrypt the session key with the private RSA key
    cipher_rsa = PKCS1_OAEP.new(private_key)
    try:
        session_key = cipher_rsa.decrypt(enc_session_key)
    except ValueError as exc:
        raise ArgosDecryptException(exc)

    # Decrypt the data with the AES session key
    cipher_aes = AES.new(session_key, AES.MODE_EAX, nonce)
    # https://pycryptodome.readthedocs.io/en/latest/src/cipher/oaep.html
    data = cipher_aes.decrypt_and_verify(ciphertext, tag)
    data_hash = SHA256.new(data)

    verify_decrypted_data_signature(
        public_key, data_hash, signature, raise_exception=True
    )
    return data.decode("utf-8")


def verify_decrypted_data_signature(
    public_key: RsaKey, data_hash, signature, raise_exception=True
):
    verifier = pss.new(public_key)
    try:
        verifier.verify(data_hash, signature)
        return True
    except (ValueError, TypeError):
        if raise_exception:
            raise ArgosSignatureException("The signature is not authentic.")
        return False


def decrypt_data_from_device(
    b64_data: str, b64_signature: str, device_public_key: str, server_private_key: str
) -> str:
    return decrypt_and_verify_data(
        b64_data,
        b64_signature,
        str_public_key=device_public_key,
        str_private_key=server_private_key,
    )


def encrypt_data_from_server(
    data: str, device_public_key: str, server_private_key: str
) -> typing.Tuple[str, str]:
    return encrypt_and_sign_data(
        data, str_public_key=device_public_key, str_private_key=server_private_key
    )
