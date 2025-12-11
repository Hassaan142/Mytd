# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import re
import tempfile
import typing
from collections.abc import Mapping
from contextlib import contextmanager

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection
from django.test import TransactionTestCase
from django.test.runner import DiscoverRunner
from rest_framework.test import APITestCase as DrfAPITestCase

from accounts.serializers import MyTokenObtainPairSerializer


class APITestCase(DrfAPITestCase):
    @contextmanager
    def show_full_diff(self):
        max_diff_original = self.maxDiff
        self.maxDiff = None
        yield None
        self.maxDiff = max_diff_original

    def _dictify(self, response_data):
        if not isinstance(response_data, Mapping):
            return response_data
        return {
            k: self._dictify(v) if isinstance(v, Mapping) else v
            for k, v in response_data.items()
        }

    def assert_response_data_equal(self, expected_response_data, actual_response_data):
        with self.show_full_diff():
            self.assertEqual(
                expected_response_data, self._dictify(actual_response_data)
            )


class BaseApiClientMixin:
    get: typing.Callable
    post: typing.Callable
    patch: typing.Callable
    put: typing.Callable
    delete: typing.Callable


class AuthAPIClientMixin(BaseApiClientMixin):
    """
    API client functionality for authentication
    """

    credentials: typing.Callable

    def force_authenticate_token(self, token):
        return self.credentials(HTTP_AUTHORIZATION="Bearer " + str(token))

    def force_authenticate(self, user):
        self.force_authenticate_token(MyTokenObtainPairSerializer.get_token(user))


class APIClientUploadFileMixin(BaseApiClientMixin):
    def _upload_file(self, url, f, method="post", content_type=None):
        close_f = False
        if not hasattr(f, "read"):
            f = open(f, "rb")
            close_f = True

        if content_type is None:
            content_type = "application/octet-stream"

        r = getattr(self, method)(
            url,
            data=f.read(),
            content_type=content_type,
            HTTP_CONTENT_DISPOSITION="attachment; filename={}".format(f.name),
        )

        if close_f:
            f.close()
        return r

    def post_file(self, url, f, content_type=None):
        return self._upload_file(url, f, method="post", content_type=content_type)

    def put_file(self, url, f, content_type=None):
        return self._upload_file(url, f, method="put", content_type=content_type)

    def post_multipart_files(self, url, f_list, content_type=None, **extra_data):
        if content_type is None:
            content_type = "application/octet-stream"

        post_data = dict(extra_data)
        for i, f in enumerate(f_list):
            close_f = False
            if not hasattr(f, "read"):
                f = open(f, "rb")
                close_f = True
            post_data[f"files[{i}]"] = SimpleUploadedFile(
                name=f.name, content=f.read(), content_type=content_type
            )
            if close_f:
                f.close()

        return self.post(url, post_data, format="multipart")


class CustomTestSuiteRunner(DiscoverRunner):
    _original_media_root = None
    _temp_media = None

    def setup_test_environment(self):
        super(CustomTestSuiteRunner, self).setup_test_environment()
        self._original_media_root = settings.MEDIA_ROOT
        self._temp_media = tempfile.TemporaryDirectory()
        settings.MEDIA_ROOT = self._temp_media.name

    def teardown_test_environment(self):
        super(CustomTestSuiteRunner, self).teardown_test_environment()
        self._temp_media.cleanup()
        settings.MEDIA_ROOT = self._original_media_root


def extract_filename_from_header(content_disposition):
    """
    Helper method to extract the filename from the Content-Disposition header.
    Handles different formats and encoding.
    """
    filename = None

    # Try to match filename with quotes
    filename_match = re.findall('filename="([^"]+)"', content_disposition)
    if filename_match:
        filename = filename_match[0]
    else:
        # Try to match filename without quotes
        filename_match = re.findall("filename=([^;]+)", content_disposition)
        if filename_match:
            filename = filename_match[0]
        else:
            # Try to match filename with UTF-8 encoding
            filename_match = re.findall("filename\\*=UTF-8''(.+)", content_disposition)
            if filename_match:
                encoded_filename = filename_match[0]
                from urllib.parse import unquote

                filename = unquote(encoded_filename)

    return filename


class TimescaleTestCase(TransactionTestCase):
    """
    Custom test case to override the default behavior of Django's APITransactionTestCase
    to allow `TRUNCATE ... CASCADE` for tables in PostgreSQL during tests.
    """

    def flush_previous_agg_data_from_db(self):
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM measuring_argosmeasurementdataset")

    def refresh_continuous_aggregate(self):
        with connection.cursor() as cursor:
            sql_query = """
                CALL refresh_continuous_aggregate(
                  'argos_data_for_endless_measurement', NULL, NULL
                );
                """
            cursor.execute(sql_query)

    def _fixture_teardown(self):
        for db_name in self._databases_names(include_mirrors=False):
            call_command(
                "flush",
                verbosity=3,
                interactive=False,
                database=db_name,
                reset_sequences=True,
                allow_cascade=True,
                inhibit_post_migrate=True,
            )
