from __future__ import annotations

import json
import re
import typing
from pydoc import locate

import logging
from django.conf import settings
from abc import ABC, abstractmethod

from django.core.exceptions import ImproperlyConfigured
from django.core.files.storage import FileSystemStorage

from system.models import ArgosRelease
from utils.storages import CustomS3Boto3Storage, storage_file_exists

logger = logging.getLogger(__name__)


class ArgosReleasesS3BotoStorage(CustomS3Boto3Storage):
    """ AWS S3 storage for argos releases """

    def __init__(self):

        if not getattr(settings, 'AWS_ARGOS_RELEASES_BUCKET_NAME', None):
            raise ImproperlyConfigured("You have to provide `settings.AWS_ARGOS_RELEASES_BUCKET_NAME`.")

        _max_age = 60 * 60 * 24 * 365
        super().__init__(
            default_acl='authenticated-read',
            bucket_name=settings.AWS_ARGOS_RELEASES_BUCKET_NAME,
            querystring_expire=300,
        )


class ArgosReleasesLocalStorage(FileSystemStorage):
    def __init__(self):
        super().__init__(location=settings.SYSTEM_DATA_ROOT)


class ArgosReleasesFetcher(ABC):
    @abstractmethod
    def get_releases(self) -> typing.List:
        ...


class StorageArgosReleasesFetcher(ArgosReleasesFetcher):
    def get_releases(self) -> typing.List:
        storage_class = locate(settings.ARGOS_RELEASES_STORAGE)
        if storage_class is None:
            raise Exception("Storage class not found")

        storage = storage_class()
        try:
            dir_items = storage.listdir("argos_releases")
        except FileNotFoundError as exc:
            logger.warning(exc)
            return []

        if len(dir_items) < 2:
            raise Exception("Unexpected result")

        releases = []
        for item in dir_items[1]:
            if not item.endswith("tar") and not item.endswith("tar.gz"):
                # skip everything which is not an archive
                continue

            archive_file_name = item.replace(".tar", "").replace(".gz", "")
            meta_file_path = "argos_releases/{}.txt".format(archive_file_name)
            release = {"version": re.sub(r"argos[:_ ]", "", archive_file_name), "deps": {}}

            if storage_file_exists(storage, meta_file_path):
                with storage.open(meta_file_path) as f:
                    meta_content = json.load(f)
                    if "deps" in meta_content:
                        release["deps"] = meta_content["deps"]

            releases.append(release)

        return releases


def read_and_store_argos_versions():
    fetcher = StorageArgosReleasesFetcher()
    releases = fetcher.get_releases()

    for release in releases:
        ArgosRelease.objects.update_or_create(
            version=release["version"],
            defaults={"dependencies": release["deps"]},
        )
