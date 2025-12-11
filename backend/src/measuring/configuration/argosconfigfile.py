# -*- coding: utf-8 -*-

import json


__all__ = ['ArgosConfigDecryptException', 'ArgosConfigFileEncrypt']

from measuring.utils.argos.encryption import decrypt_and_verify_data, encrypt_data_from_server


class ArgosConfigDecryptException(RuntimeError):
    pass


class ArgosConfigFileEncrypt:

    @staticmethod
    def encrypt_content(content: str, server_private_key: str, device_public_key: str) -> dict:
        encrypted_content, signature = encrypt_data_from_server(
            data=content,
            device_public_key=device_public_key,
            server_private_key=server_private_key
        )
        data = {
            "signature": signature,
            "content": encrypted_content
        }
        return data

    @staticmethod
    def decrypt_content(decrypted_data: str, device_private_key: str, server_public_key: str) -> str:
        config_data = json.loads(decrypted_data)

        return decrypt_and_verify_data(
            b64_data=config_data['content'],
            b64_signature=config_data['signature'],
            str_private_key=device_private_key,
            str_public_key=server_public_key
        )
