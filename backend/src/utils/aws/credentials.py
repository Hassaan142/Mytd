# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import logging
import typing

import boto3
import json

from botocore.exceptions import ClientError
from django.conf import settings


logger = logging.getLogger(__name__)


class AwsSecretsManager:
    def __init__(
        self,
        aws_access_key_id: str = None,
        aws_secret_access_key: str = None,
        region: str = "eu-central-1",
        fallback_to_settings: bool = True,
    ):
        self._client = boto3.client(
            "secretsmanager",
            aws_access_key_id=aws_access_key_id
            or (
                getattr(settings, "AWS_ACCESS_KEY_ID", None)
                if fallback_to_settings
                else None
            ),
            aws_secret_access_key=aws_secret_access_key
            or (
                getattr(settings, "AWS_SECRET_ACCESS_KEY", None)
                if fallback_to_settings
                else None
            ),
            region_name=region
            or (
                getattr(settings, "AWS_DEFAULT_REGION", None)
                if fallback_to_settings
                else None
            ),
            endpoint_url=getattr(settings, "AWS_S3_ENDPOINT_URL", None),
        )

    def get_secret(
        self, name: str, json_value: bool = False
    ) -> typing.Union[str, dict]:
        raw_str = self._client.get_secret_value(SecretId=name)["SecretString"]
        return json.loads(raw_str) if json_value else raw_str

    def get_or_create_secret(
        self, name: str, default: typing.Union[str, dict], json_value: bool = False
    ) -> (bool, typing.Union[str, dict]):
        """
        Get secret from AWS secrets manager.
        If the secret does not exist, the secret is created with value set to `default`.

        Be aware that the application needs the proper rights to create the secret.
        Else an exception is raised.
        """
        try:
            return self.get_secret(name, json_value)
        except ClientError as e:
            if e.response["Error"]["Code"] == "ResourceNotFoundException":
                self._client.create_secret(
                    Name=name,
                    SecretString=json.dumps(default) if json_value else default,
                )
                logger.info("AWS Secret `%s` created", name)
                # Try to get secret again to ensure the secret has been created successfully
                return self.get_secret(name, json_value)
            raise

    def create_or_update_secret(
        self, name: str, default: typing.Union[str, dict], json_value: bool = False
    ):
        """
        Create secret from AWS secrets manager.
        If the secret does already exist, the secret is updated with a value set to `default`.

        Be aware that the application needs the proper rights to create the secret.
        Else an exception is raised.
        """
        value = json.dumps(default) if json_value else default
        try:
            self.get_secret(name, json_value)
        except ClientError as e:
            if e.response["Error"]["Code"] == "ResourceNotFoundException":
                self._client.create_secret(
                    Name=name,
                    SecretString=value,
                )
                logger.info("AWS Secret `%s` created", name)
            else:
                raise
        else:
            self._client.update_secret(
                SecretId=name,
                SecretString=value,
            )
            logger.info("AWS Secret `%s` updated", name)

        # Try to get secret again to ensure the secret has been created successfully
        return self.get_secret(name, json_value)


def aws_secrets_manager_get_or_create_secret(
    name: str,
    default: typing.Union[str, dict],
    json_value: bool = False,
    *args,
    **kwargs,
) -> (bool, typing.Union[str, dict]):
    return AwsSecretsManager(*args, **kwargs).get_or_create_secret(
        name, default, json_value=json_value
    )


def aws_secrets_manager_update_or_create_secret(
    name: str,
    default: typing.Union[str, dict],
    json_value: bool = False,
    *args,
    **kwargs,
) -> (bool, typing.Union[str, dict]):
    return AwsSecretsManager(*args, **kwargs).create_or_update_secret(
        name, default, json_value=json_value
    )


def aws_secrets_manager_get_secret(
    name, json_value: bool = False, *args, **kwargs
) -> typing.Union[str, dict]:
    return AwsSecretsManager(*args, **kwargs).get_secret(name, json_value=json_value)
