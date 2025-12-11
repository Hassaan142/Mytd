# -*- coding: utf-8 -*-
from typing import Any

from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa


__all__ = [
    'generate_rsa_private_key',
    'generate_rsa_private_key_encoded',
    'generate_rsa_public_key',
    'generate_rsa_public_key_encoded',
    'generate_private_public_key_pair',
    'generate_private_public_key_pair_encoded',
]


def generate_rsa_private_key() -> Any:
    return rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
        backend=default_backend()
    )


def generate_rsa_private_key_encoded(private_key: Any=None) -> str:
    if private_key is None:
        private_key = generate_rsa_private_key()
    return private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption()
    ).decode("utf-8")


def generate_rsa_public_key(private_key: Any=None) -> Any:
    if private_key is None:
        private_key = generate_rsa_private_key()
    return private_key.public_key()


def generate_rsa_public_key_encoded(public_key: Any=None, private_key: Any=None):
    if public_key is None:
        public_key = generate_rsa_public_key(private_key)
    return public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")


def generate_private_public_key_pair():
    private_key = generate_rsa_private_key()
    return private_key, generate_rsa_public_key(private_key)


def generate_private_public_key_pair_encoded():
    private_key, public_key = generate_private_public_key_pair()
    return generate_rsa_private_key_encoded(private_key), generate_rsa_public_key_encoded(public_key)