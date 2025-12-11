# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import datetime
import os
import shutil
from time import time
from urllib.parse import urlparse

from botocore.signers import CloudFrontSigner
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from django.conf import settings
from django.contrib.staticfiles.storage import (
    ManifestFilesMixin,
    ManifestStaticFilesStorage,
)
from django.core.exceptions import ImproperlyConfigured
from django.core.files import File
from django.core.files.storage import FileSystemStorage
from django.utils.http import http_date
from storages.backends.s3boto3 import S3Boto3Storage

from utils.aws.credentials import aws_secrets_manager_get_or_create_secret


class OverwriteStorage(FileSystemStorage):
    def get_available_name(self, name, max_length=None):
        """
        Replace a file on save if it already exists
        """
        if storage_file_exists(self, name):
            os.remove(self.path(name))
        return name

    def copy(self, src_name, dst_name):
        if not storage_file_exists(self, src_name):
            return False

        os.makedirs(self.path(os.path.dirname(dst_name)), exist_ok=True)
        shutil.copyfile(self.path(src_name), self.path(dst_name))

        return True

    def copy_from_outside(self, src_path, dst_name):
        os.makedirs(self.path(os.path.dirname(dst_name)), exist_ok=True)
        shutil.copyfile(src_path, self.path(dst_name))
        return True

    def open(self, name, mode="rb"):
        if not os.path.exists(os.path.dirname(name)):
            os.makedirs(self.path(os.path.dirname(name)), exist_ok=True)
        return super().open(name, mode)


class WorkaroundDrfYasgIssue761Mixin:
    """
    # Workaround for https://github.com/axnsan12/drf-yasg/issues/761:
    """

    patterns = (
        (
            "*.css",
            (
                "(?P<matched>url\\(['\"]{0,1}\\s*(?P<url>.*?)[\"']{0,1}\\))",
                (
                    "(?P<matched>@import\\s*[\"']\\s*(?P<url>.*?)[\"'])",
                    '@import url("%(url)s")',
                ),
            ),
        ),
    )


class StaticRootStorage(WorkaroundDrfYasgIssue761Mixin, ManifestStaticFilesStorage):
    """Manifest static files storage"""


class S3TransferIssue80WorkaroundFile(File):
    """
    Django File wrapper to be used as workaround in `CustomS3Boto3Storage` class for
    https://github.com/boto/s3transfer/issues/80
    """

    def close(self):
        pass


class CustomS3Boto3Storage(S3Boto3Storage):
    """Custom S3 boto storage"""

    get_created_time = S3Boto3Storage.get_modified_time

    def _save(self, name, content):
        # workaround for https://github.com/boto/s3transfer/issues/80
        content = S3TransferIssue80WorkaroundFile(content)
        return super()._save(name, content)

    def copy(self, src_name, dst_name) -> bool:
        if not storage_file_exists(self, src_name):
            raise FileNotFoundError

        copy_source = {
            "Bucket": settings.AWS_STORAGE_MEDIA_BUCKET_NAME,
            "Key": src_name,
        }
        super().bucket.meta.client.copy(
            copy_source, settings.AWS_STORAGE_MEDIA_BUCKET_NAME, dst_name
        )

        return True


class StaticRootS3BotoStorage(
    WorkaroundDrfYasgIssue761Mixin, ManifestFilesMixin, CustomS3Boto3Storage
):
    """AWS S3 storage for static files"""

    location = settings.SERVICE_ID
    file_overwrite = False

    def __init__(self):
        if not getattr(settings, "AWS_STORAGE_STATIC_BUCKET_NAME", None):
            raise ImproperlyConfigured(
                "You have to provide `settings.AWS_STORAGE_STATIC_BUCKET_NAME`."
            )

        _max_age = 60 * 60 * 24 * 365

        super().__init__(
            default_acl="public-read",
            bucket_name=settings.AWS_STORAGE_STATIC_BUCKET_NAME,
            custom_domain=(
                settings.AWS_S3_CUSTOM_STATIC_DOMAIN.strip("/")
                if settings.AWS_S3_CUSTOM_STATIC_DOMAIN
                else None
            ),
            object_parameters={
                "StorageClass": "REDUCED_REDUNDANCY",
                "Expires": http_date(time() + _max_age),
                "CacheControl": "public, max-age=" + str(_max_age),
            },
            querystring_auth=False,
            gzip=True,
        )


class MediaRootS3BotoStorage(CustomS3Boto3Storage):
    """AWS S3 storage for media files"""

    cloud_front_signer: CloudFrontSigner = None

    @staticmethod
    def _get_cloud_front_signer(cloud_front_key):
        cloud_front_credentials = aws_secrets_manager_get_or_create_secret(
            cloud_front_key,
            default={
                "access_key_id": settings.AWS_ACCESS_KEY_ID,
                "private_key": settings.AWS_SECRET_DEFAULT_CLOUD_FRONT_PRIVATE_KEY,
            },
            json_value=True,
        )

        def rsa_signer(msg):
            private_key = serialization.load_pem_private_key(
                cloud_front_credentials["private_key"].encode(),
                password=None,
                backend=default_backend(),
            )
            return private_key.sign(msg, padding.PKCS1v15(), hashes.SHA1())

        return CloudFrontSigner(cloud_front_credentials["access_key_id"], rsa_signer)

    def __init__(self, object_parameters=None):
        if object_parameters:
            self.object_parameters = object_parameters

        if not getattr(settings, "AWS_STORAGE_MEDIA_BUCKET_NAME", None):
            raise ImproperlyConfigured(
                "You have to provide `settings.AWS_STORAGE_MEDIA_BUCKET_NAME`."
            )

        self._cloud_front_key = getattr(settings, "AWS_SECRET_CLOUD_FRONT_KEY", None)

        if self._cloud_front_key and MediaRootS3BotoStorage.cloud_front_signer is None:
            MediaRootS3BotoStorage.cloud_front_signer = (
                MediaRootS3BotoStorage._get_cloud_front_signer(self._cloud_front_key)
            )

        super().__init__(
            default_acl="authenticated-read",
            bucket_name=settings.AWS_STORAGE_MEDIA_BUCKET_NAME,
            # Workaround:
            # When setting the custom domain django storages does not apply signing.
            # This is what we want when using custom cloud front signing.
            # See code in `url(...)` further down.
            custom_domain=(
                None
                if MediaRootS3BotoStorage.cloud_front_signer is None
                else getattr(settings, "AWS_S3_CUSTOM_MEDIA_DOMAIN", None)
            ),
            querystring_expire=300,
        )

    # noinspection PyMethodOverriding
    def url(self, name, parameters=None, expire=None):
        url = self._get_url(super().url(name, parameters, expire), expire)
        if (
            not settings.AWS_S3_CUSTOM_MEDIA_DOMAIN
            or MediaRootS3BotoStorage.cloud_front_signer is not None
        ):
            return url

        # Workaround for the case when we want to use a custom domain
        # without cloud front signing.
        # Also see the code in __init__() regarding the `custom_domain` parameter.
        # https://github.com/jschneier/django-storages/issues/165#issuecomment-810166563
        return (
            urlparse(url)
            ._replace(scheme="", netloc=settings.AWS_S3_CUSTOM_MEDIA_DOMAIN)
            .geturl()
        )

    def _get_url(self, url, expire=None):
        if not MediaRootS3BotoStorage.cloud_front_signer:
            return url

        if expire is None:
            expire = self.querystring_expire
        expire_date = datetime.datetime.now() + datetime.timedelta(seconds=expire)

        return MediaRootS3BotoStorage.cloud_front_signer.generate_presigned_url(
            url, date_less_than=expire_date
        )


def storage_file_exists(storage, file_path):
    # Workaround https://github.com/jschneier/django-storages/issues/1430
    try:
        storage.size(file_path)
        return True
    except FileNotFoundError:
        return False
