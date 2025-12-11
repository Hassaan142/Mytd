# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import copy
import datetime
import itertools
import json
import os
import tempfile
import typing

# noinspection PyProtectedMember
from collections import OrderedDict
from collections.abc import Mapping
from dataclasses import asdict
from io import BytesIO
from operator import attrgetter
from unittest import mock
from urllib.parse import urlparse

import factory
import pandas as pd
import pytz
import responses
from Crypto.PublicKey import RSA
from django.conf import settings
from django.contrib.gis.geos import Point
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db.models import Min
from django.http import StreamingHttpResponse
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.http import urlencode
from django.utils.timezone import get_fixed_timezone
from rest_framework import status
from rest_framework.exceptions import ErrorDetail
from rest_framework.response import Response
from rest_framework.test import APIClient, APITestCase
from rest_framework_simplejwt.tokens import AccessToken
from user_tasks.models import UserTaskArtifact, UserTaskStatus

from accounts.conf import settings as accounts_settings
from accounts.models import User
from accounts.tests.factory import CustomerUserFactory, DistributorUserFactory
from accounts.token_claims import JwtClaims
from measuring.data.managers import DayTimes
from measuring.exceptions import ArgosMeasurementTrackCountingFailed
from measuring.importing.argos import (
    ArgosDistance,
    ArgosMeasurementFileParser,
    ArgosPortLine,
)
from measuring.importing.tests.port_lines import (
    DISTANCES_EKZ_WEIDEN,
    DISTANCES_MAUSPFAD,
    INFER_PORT_LINES_REQUEST_DATA,
    POLYGON_NAMES_WITH_DOUBLES_TEST,
    PORT_LINES_EKZ_WEIDEN,
    PORT_LINES_MAUSPFAD,
    PORT_LINES_UNI_MENSA_1_2_0,
)
from measuring.models import (
    AIR_GREEN_INSTRUMENT_TYPE,
    ARGOS_OPERATION_MODE_PERMANENT,
    AirGreenMeasurement,
    ArgosInstrumentConfiguration,
    ArgosInstrumentStatus,
    ArgosMeasurement,
    ArgosMeasurementDataSet,
    ArgosMeasurementUpload,
    Measurement,
    MeasuringInstrument,
    MeasuringSite,
)
from measuring.tests.factory import (
    AirGreenMeasurementFactory,
    ArgosInstrumentConfigurationFactory,
    ArgosMeasurementFactory,
    MeasuringInstrumentFactory,
    MeasuringInstrumentPatchFactory,
    MeasuringInstrumentUpdateFactory,
    MeasuringSiteFactory,
)
from measuring.utils.argos.datastructures import ArgosODFilter
from measuring.utils.datastructures import (
    ArgosMeasurementTimeline,
    ArgosMeasuringInstrumentOperationMode,
    InstrumentTeltonikaRMSInfo,
    MeasuringObjectMultiDirection,
    MeasuringObjectVehicleClass,
    TeltonikaDeviceSeries,
)
from organizations.tests.factory import CustomerFactory
from system.models import MeasuringInstrumentPatch
from system.tests.factory import PatchFactory
from system.tests.views.test_patch import PatchAPIClient
from utils.argos.client import get_signed_headers
from utils.aws.iot import IotCertificate
from utils.drf.parsers import camel_to_snake
from utils.encryption import (
    generate_private_public_key_pair_encoded,
    generate_rsa_public_key_encoded,
)
from utils.tests import (
    APIClientUploadFileMixin,
    AuthAPIClientMixin,
    extract_filename_from_header,
)
from utils.tusd import (
    clean_tusd_file,
    create_tusd_upload_from_file,
    open_tusd_file,
    tusd_files_exist,
)
from utils.uuid import validate_uuid


class MeasuringAPIClientMixin(APIClientUploadFileMixin):
    """
    API client functionality for measuring app
    """

    get: typing.Callable
    put: typing.Callable
    patch: typing.Callable
    post: typing.Callable
    delete: typing.Callable

    def get_measuring_instruments(self, owner_id=None):
        url = reverse("v1:measuring:measuring-instrument-list")
        params = {}
        if owner_id:
            params["owner"] = owner_id
        return self.get(url, params)

    def get_measuring_instrument(self, serial_lookup):
        url = reverse(
            "v1:measuring:measuring-instrument-detail",
            kwargs={"serial": serial_lookup},
        )
        return self.get(url)

    def create_measuring_instrument(self, **kwargs):
        url = reverse("v1:measuring:measuring-instrument-list")
        return self.post(url, data=kwargs, format="json")

    # noinspection PyUnusedLocal
    def get_measuring_instrument_argos_provision(self, serial_lookup, **kwargs):
        url = reverse(
            "v1:measuring:measuring-instrument-argos-provision",
            kwargs={"serial": serial_lookup},
        )
        return self.get(url)

    def create_measuring_instrument_argos_provision(self, serial_lookup, **kwargs):
        url = reverse(
            "v1:measuring:measuring-instrument-argos-provision",
            kwargs={"serial": serial_lookup},
        )
        return self.put(url, data=kwargs, format="json")

    def delete_measuring_instrument_argos_provision(self, serial_lookup):
        url = reverse(
            "v1:measuring:measuring-instrument-argos-deprovision",
            kwargs={"serial": serial_lookup},
        )
        return self.delete(url, format="json")

    def create_measuring_instrument_argos_configuration(
        self, measuring_instrument_serial, download_file=False, **kwargs
    ):
        url = reverse(
            "v1:measuring:measuring-instruments-argos-configurations-list",
            kwargs={"measuring_instrument_serial": measuring_instrument_serial},
        )
        return self.post(
            url,
            data=kwargs,
            params={"download-file": download_file},
            format="json",
            **{
                "QUERY_STRING": urlencode(
                    {"download-file": int(download_file)}, doseq=True
                ),
            },
        )

    def delete_measuring_instrument_argos_configuration(
        self,
        measuring_instrument_serial,
        pk,
    ):
        url = reverse(
            "v1:measuring:measuring-instruments-argos-configurations-detail",
            kwargs={
                "measuring_instrument_serial": measuring_instrument_serial,
                "pk": pk,
            },
        )
        return self.delete(
            url,
            format="json",
        )

    def get_measuring_instrument_argos_configurations(
        self, measuring_instrument_serial
    ):
        url = reverse(
            "v1:measuring:measuring-instruments-argos-configurations-list",
            kwargs={"measuring_instrument_serial": measuring_instrument_serial},
        )
        return self.get(url)

    def get_measuring_instrument_argos_configuration(
        self, pk, measuring_instrument_serial
    ):
        url = reverse(
            "v1:measuring:measuring-instruments-argos-configurations-detail",
            kwargs={
                "pk": pk,
                "measuring_instrument_serial": measuring_instrument_serial,
            },
        )
        return self.get(url)

    def get_measuring_instrument_argos_config_file_unencrypted(self, serial_lookup):
        url = reverse(
            "v1:measuring:measuring-instrument-get-config-file-argos-unencrypted",
            kwargs={"serial": serial_lookup},
        )
        return self.get(url)

    @staticmethod
    def get_measuring_instrument_patch_url(patch_id, measuring_instrument_serial):
        return reverse(
            "v1:measuring:measuring-instruments-patches-detail",
            kwargs={
                "patch_id": patch_id,
                "measuring_instrument_serial": measuring_instrument_serial,
            },
        )

    @staticmethod
    def get_measuring_instrument_patches_url(measuring_instrument_serial):
        return reverse(
            "v1:measuring:measuring-instruments-patches-list",
            kwargs={"measuring_instrument_serial": measuring_instrument_serial},
        )

    @staticmethod
    def get_confirm_measuring_instrument_patch_url(
        patch_id, measuring_instrument_serial
    ):
        return reverse(
            "v1:measuring:measuring-instruments-patches-confirm",
            kwargs={
                "patch_id": patch_id,
                "measuring_instrument_serial": measuring_instrument_serial,
            },
        )

    def upload_measuring_instrument_patch(
        self, patch_id, measuring_instrument_serial, f
    ):
        url = self.get_measuring_instrument_patch_url(
            patch_id, measuring_instrument_serial
        )
        return self.put_file(url, f)

    def get_measuring_instrument_patches(self, measuring_instrument_serial):
        url = self.get_measuring_instrument_patches_url(measuring_instrument_serial)
        return self.get(url)

    def get_measuring_instrument_patch(self, patch_id, measuring_instrument_serial):
        url = self.get_measuring_instrument_patch_url(
            patch_id, measuring_instrument_serial
        )
        return self.get(url)

    def confirm_measuring_instrument_patch(self, patch_id, measuring_instrument_serial):
        url = self.get_confirm_measuring_instrument_patch_url(
            patch_id, measuring_instrument_serial
        )
        return self.put(url)

    def update_measuring_instrument(self, serial_lookup, **kwargs):
        url = reverse(
            "v1:measuring:measuring-instrument-detail",
            kwargs={"serial": serial_lookup},
        )
        return self.put(url, data=kwargs, format="json")

    def change_measuring_instrument(self, serial_lookup, **kwargs):
        url = reverse(
            "v1:measuring:measuring-instrument-detail",
            kwargs={"serial": serial_lookup},
        )
        return self.patch(url, data=kwargs, format="json")

    def delete_measuring_instrument(self, serial_lookup):
        url = reverse(
            "v1:measuring:measuring-instrument-detail",
            kwargs={"serial": serial_lookup},
        )
        return self.delete(url, format="json")

    def download_measuring_instruments_csv_export(self):
        url = reverse("v1:measuring:measuring-instrument-csv-export")
        return self.get(url)

    def get_measuring_sites(self):
        url = reverse("v1:measuring:measuring-site-list")
        return self.get(url)

    def get_measuring_site(self, pk):
        url = reverse("v1:measuring:measuring-site-detail", kwargs={"pk": pk})
        return self.get(url)

    def create_measuring_site(self, **kwargs):
        url = reverse("v1:measuring:measuring-site-list")
        return self.post(url, data=kwargs, format="json")

    def update_measuring_site(self, pk, **kwargs):
        url = reverse("v1:measuring:measuring-site-detail", kwargs={"pk": pk})
        return self.put(url, data=kwargs, format="json")

    def change_measuring_site(self, pk, **kwargs):
        url = reverse("v1:measuring:measuring-site-detail", kwargs={"pk": pk})
        return self.patch(url, data=kwargs, format="json")

    def delete_measuring_site(self, pk):
        url = reverse("v1:measuring:measuring-site-detail", kwargs={"pk": pk})
        return self.delete(url, format="json")

    def upload_argos_measurement(self, pk, filename):
        url = reverse("v1:measuring:measuring-site-upload-argos", kwargs={"pk": pk})
        return self.post(url, data={"argos_tusd_file": filename}, format="json")

    def split_upload_argos_measurement(
        self,
        pk,
        argos_tusd_file,
        timelines: typing.Sequence[ArgosMeasurementTimeline],
        merge_with_argos_tusd_file=None,
    ):
        url = reverse(
            "v1:measuring:measuring-site-split-upload-argos", kwargs={"pk": pk}
        )
        timelines_data = [
            {
                "start": timeline.start,
                "end": timeline.end,
            }
            for timeline in timelines
        ]
        data = {"argos_tusd_file": argos_tusd_file, "timelines": timelines_data}
        if merge_with_argos_tusd_file:
            data["merge_with_argos_tusd_file"] = merge_with_argos_tusd_file
        return self.post(url, data=data, format="json")

    def batch_upload_argos_measurement(self, pk, filename_list):
        url = reverse(
            "v1:measuring:measuring-site-batch-upload-argos", kwargs={"pk": pk}
        )
        return self.post(url, {"argos_tusd_files": filename_list}, format="json")

    def merge_upload_argos_measurement(
        self, pk, argos_tusd_file, merge_with_argos_tusd_file
    ):
        url = reverse(
            "v1:measuring:measuring-site-merge-upload-argos", kwargs={"pk": pk}
        )
        return self.post(
            url,
            {
                "argos_tusd_file": argos_tusd_file,
                "merge_with_argos_tusd_file": merge_with_argos_tusd_file,
            },
            format="json",
        )

    def upload_argos_measurement_tus_hook_pre_create(
        self, serial, device_private_key, data
    ):
        tus_hook_url = "/tus/"

        tus_uri = "/files/"
        tus_method = "POST"
        headers = get_signed_headers(
            serial=serial,
            device_private_key=device_private_key,
            host=f"tus.{settings.DOMAIN}",
            uri=tus_uri,
            method=tus_method,
        )
        data_copy = dict(data)
        data_copy["http_request"] = {
            "uri": tus_uri,
            "method": tus_method,
            "header": {
                "tus_resumable": ["1.0.0"],
                **{k.lower(): [v] for k, v in headers.items()},
            },
        }
        return self.post(
            tus_hook_url,
            data_copy,
            format="json",
            HTTP_HOOK_NAME="pre-create",
        )

    def upload_argos_measurement_tus_hook_post_finish(self, serial, data):
        tus_hook_url = "/tus/"
        data_copy = dict(data)
        data_copy["http_request"] = {
            "header": {
                "device_serial": [serial],
            },
        }
        return self.post(
            tus_hook_url,
            data_copy,
            format="json",
            HTTP_HOOK_NAME="post-finish",
        )

    def get_measurements(self, **params):
        params.setdefault("limit", 10)
        url = reverse("v1:measuring:measurement-list")
        return self.get(url, params)

    def get_argos_measurements(self):
        url = reverse("v1:measuring:argos-measurement-list")
        return self.get(url)

    def get_argos_measurement(self, pk):
        url = reverse("v1:measuring:argos-measurement-detail", kwargs={"pk": pk})
        return self.get(url)

    def create_argos_measurement(self, **kwargs):
        url = reverse("v1:measuring:argos-measurement-list")
        return self.post(url, data=kwargs, format="json")

    def update_argos_measurement(self, pk, **kwargs):
        url = reverse("v1:measuring:argos-measurement-detail", kwargs={"pk": pk})
        return self.put(url, data=kwargs, format="json")

    def change_argos_measurement(self, pk, **kwargs):
        url = reverse("v1:measuring:argos-measurement-detail", kwargs={"pk": pk})
        return self.patch(url, data=kwargs, format="json")

    def delete_argos_measurement(self, pk):
        url = reverse("v1:measuring:argos-measurement-detail", kwargs={"pk": pk})
        return self.delete(url, format="json")

    def retrieve_argos_measurement_data(self, pk, **kwargs):
        url = reverse("v1:measuring:argos-measurement-data", kwargs={"pk": pk})
        return self.get(url, kwargs)

    def update_argos_measurement_data(self, pk, force_old_counting=False):
        url = reverse("v1:measuring:argos-measurement-update-data", kwargs={"pk": pk})
        return self.post(
            url, data={"force_old_counting": force_old_counting}, format="json"
        )

    def report_argos_measurement(self, report_type, pk, **kwargs):
        url = reverse(
            "v1:measuring:argos-measurement-report-{}".format(report_type),
            kwargs={"pk": pk},
        )
        return self.post(url, data=kwargs, format="json")

    def pdf_report_measurement(self, pk, **kwargs):
        return self.report_argos_measurement("pdf", pk, **kwargs)

    def xls_report_measurement(self, pk, **kwargs):
        return self.report_argos_measurement("xls", pk, **kwargs)

    def download_measurement_csv_export(self, pk):
        url = reverse("v1:measuring:measurement-csv-export", kwargs={"pk": pk})
        return self.get(url)

    def duplicate_measurement(self, pk):
        url = reverse("v1:measuring:argos-measurement-duplicate", kwargs={"pk": pk})
        return self.post(url)

    def download_measurement_excel_csv_export(self, pk):
        url = reverse("v1:measuring:measurement-excel-csv-export", kwargs={"pk": pk})
        return self.get(url)

    def download_measurement_lisa_csv_export(self, pk):
        url = reverse("v1:measuring:measurement-lisa-csv-export", kwargs={"pk": pk})
        return self.get(url)

    def get_argos_measurement_data_sets(self, measurement_pk):
        url = reverse(
            "v1:measuring:argos-measurement-data-sets-list",
            kwargs={"measurement_pk": measurement_pk},
        )
        return self.get(url)

    def get_argos_measurement_data_set(self, pk, measurement_pk):
        url = reverse(
            "v1:measuring:argos-measurement-data-sets-detail",
            kwargs={"pk": pk, "measurement_pk": measurement_pk},
        )
        return self.get(url)

    def get_argos_measurement_data_set_analysis_tracks(
        self, pk, measurement_pk, **params
    ):
        url = reverse(
            "v1:measuring:argos-measurement-data-sets-get-analysis-tracks",
            kwargs={"pk": pk, "measurement_pk": measurement_pk},
        )
        return self.get(url, params)

    def change_argos_measurement_data_set(self, pk, measurement_pk, **kwargs):
        url = reverse(
            "v1:measuring:argos-measurement-data-sets-detail",
            kwargs={"pk": pk, "measurement_pk": measurement_pk},
        )
        return self.patch(url, data=kwargs, format="json")

    def download_argos_file(self, pk, measurement_pk):
        url = reverse(
            "v1:measuring:argos-measurement-data-sets-generate-modified-argos-file",
            kwargs={
                "pk": pk,
                "measurement_pk": measurement_pk,
            },
        )
        return self.get(url)

    def infer_port_lines_from_distances_and_snapshot_dimensions(
        self, measurement_pk, data
    ):
        url = reverse(
            "v1:measuring:argos-measurement-get-orthogonal-port-lines",
            kwargs={"pk": measurement_pk},
        )
        return self.post(url, data=data, format="json")

    def measuring_instrument_decrypt_password(self, serial_lookup, **kwargs):
        base_url = reverse(
            "v1:measuring:measuring-instrument-detail",
            kwargs={"serial": serial_lookup},
        )
        url = f"{base_url}su-decrypt-key/"
        return self.post(url, data=kwargs.get("body"), format="json")

    def measuring_instrument_update_airgreen_location(self, serial, **kwargs):
        url = reverse(
            "v1:measuring:measuring-instrument-update-airgreen-location",
            kwargs={"serial": serial},
        )
        return self.post(url, data=kwargs, format="json")

    def get_airgreen_measurement(self, pk):
        url = reverse("v1:measuring:airgreen-measurement-detail", kwargs={"pk": pk})
        return self.get(url)

    def put_wifi_ip_address(self, pk, **kwargs):
        url = reverse(
            "v1:measuring:measuring-instrument-set-wifi-ip-address",
            kwargs={"serial": pk},
        )
        return self.put(url, data=kwargs.get("body"), format="json")


class MeasuringAPIClient(AuthAPIClientMixin, MeasuringAPIClientMixin, APIClient):
    """
    API client for measuring app
    """


class MeasuringInstrumentsAPITests(APITestCase):
    """
    Test suite for `measuring.MeasuringInstrument` API endpoints
    """

    client_class = MeasuringAPIClient

    def setUp(self):
        self.superuser_distributor_dc = DistributorUserFactory(is_superuser=True)
        self.user_distributor_x = DistributorUserFactory()
        self.user_customer_x = CustomerUserFactory(
            organization__parent_distributor=self.user_distributor_x.organization
        )

        self.distributor_dc = self.superuser_distributor_dc.organization
        self.distributor_x = self.user_distributor_x.organization
        self.customer_x = self.user_customer_x.organization
        self.customer_x2 = CustomerFactory(parent_distributor=self.distributor_x)

        self.instrument_distributor_dc = MeasuringInstrumentFactory(
            instrument_type="argos", owner=self.distributor_dc
        )
        self.instrument_distributor_x = MeasuringInstrumentFactory(
            instrument_type="argos", owner=self.distributor_x
        )
        self.instrument_customer_x = MeasuringInstrumentFactory(
            instrument_type="argos", owner=self.customer_x
        )

    def test_can_list_only_own_measuring_instruments_if_caller_is_customer(
        self,
    ):
        """
        Test that a simple customer user can query only his measuring instruments
        """
        self.client.force_authenticate(self.user_customer_x)
        response = self.client.get_measuring_instruments()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data), 1)

    def test_can_list_own_and_customer_measuring_instruments_if_caller_distributor(
        self,
    ):
        """
        Test that a simple distributor user can query only his measuring instruments
        plus the instruments of his customers
        """
        self.client.force_authenticate(self.user_distributor_x)
        response = self.client.get_measuring_instruments()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data), 2)

    def test_list_measuring_instrument_includes_nested_owner_if_caller_is_distributor(
        self,
    ):
        """
        Test that a response for listing all measuring instruments includes
        the nested owner if the caller is a distributor user
        """
        self.client.force_authenticate(self.user_distributor_x)
        response = self.client.get_measuring_instruments()
        self.assertIsInstance(response.data[0]["owner"], Mapping)

    def test_can_list_all_measuring_instruments_if_caller_is_superuser(self):
        """
        Test that a super user can query all measuring instruments
        """
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.get_measuring_instruments()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data), 3)

    def test_can_list_all_provided_organization_measuring_instruments_if_superuser(
        self,
    ):
        """Test that a superuser can filter the endpoint by an organization id."""
        n_instruments = 3
        owner = self.customer_x
        MeasuringInstrumentFactory.create_batch(
            instrument_type="argos",
            owner=owner,
            # ensure we exactly get `n_instruments` instruments for the provided owner
            size=n_instruments - owner.instruments.count(),
        )
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.get_measuring_instruments(owner_id=owner.id)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data), n_instruments)

    def test_can_get_own_measuring_instrument_if_caller_is_customer(self):
        """
        Test that a simple customer can query one of his own measuring instruments
        """
        self.client.force_authenticate(self.user_customer_x)
        response = self.client.get_measuring_instrument(
            self.instrument_customer_x.serial
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_can_not_get_foreign_measuring_instrument_if_caller_is_customer(
        self,
    ):
        """
        Test that a simple customer can not query one of a foreign owner's
        measuring instruments
        """
        self.client.force_authenticate(self.user_customer_x)
        response = self.client.get_measuring_instrument(
            self.instrument_distributor_dc.serial
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    def test_can_get_measuring_instrument_from_own_customer_if_caller_is_distributor(
        self,
    ):
        """
        Test that a simple distributor can query one of his customers'
        measuring instrument
        """
        self.client.force_authenticate(self.user_distributor_x)
        response = self.client.get_measuring_instrument(
            self.instrument_customer_x.serial
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_can_not_get_foreign_measuring_instrument_if_caller_is_distributor(
        self,
    ):
        """
        Test that a simple distributor can not query one of a foreign owner's
        measuring instruments
        """
        self.client.force_authenticate(self.user_distributor_x)
        response = self.client.get_measuring_instrument(
            self.instrument_distributor_dc.serial
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    def test_can_get_foreign_measuring_instrument_if_caller_is_superuser(self):
        """
        Test that a super user can query one of a foreign owner's measuring instruments
        """
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.get_measuring_instrument(
            self.instrument_distributor_x.serial
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_get_measuring_instrument_response_fields(self):
        """
        Test fields in a response for getting a measuring instrument
        """
        self.client.force_authenticate(self.user_customer_x)
        response = self.client.get_measuring_instrument(
            self.instrument_customer_x.serial
        )

        expected_response_data = {
            "id": self.instrument_customer_x.serial,
            "url": response.wsgi_request.build_absolute_uri(
                reverse(
                    "v1:measuring:measuring-instrument-detail",
                    kwargs={"serial": self.instrument_customer_x.serial},
                )
            ),
            "instrument_type": self.instrument_customer_x.instrument_type,
            "serial": self.instrument_customer_x.serial,
            "version": "",
            "owner": response.wsgi_request.build_absolute_uri(
                reverse(
                    "v1:organizations:customer-detail",
                    kwargs={"pk": self.instrument_customer_x.owner.pk},
                )
            ),
            "is_provision_completed": False,
            "patches": response.wsgi_request.build_absolute_uri(
                reverse(
                    "v1:measuring:measuring-instruments-patches-list",
                    kwargs={
                        "measuring_instrument_serial": self.instrument_customer_x.serial
                    },
                )
            ),
            "n_configurations": 0,
            "configurations": response.wsgi_request.build_absolute_uri(
                reverse(
                    "v1:measuring:measuring-instruments-"
                    f"{self.instrument_customer_x.instrument_type}-configurations-list",
                    kwargs={
                        "measuring_instrument_serial": self.instrument_customer_x.serial
                    },
                )
            ),
            "status": None,
            "flat_rate_start_date": None,
            "flat_rate_end_date": None,
            "postpaid_enabled": False,
            "postpaid_rate_per_hour": None,
            "postpaid_currency": "EUR",
        }
        self.assertEqual(response.data, expected_response_data)

    def test_get_measuring_instrument_includes_nested_owner_if_caller_is_distributor(
        self,
    ):
        """
        Test that a response for getting a measuring instrument includes the nested
        owner if the caller is a distributor user
        """
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.get_measuring_instrument(
            self.instrument_customer_x.serial
        )
        self.assertIsInstance(response.data["owner"], Mapping)

    def test_can_not_create_measuring_instrument_if_caller_is_not_superuser(
        self,
    ):
        """
        Test that a simple customer/distributor can not create a new measuring
        instrument instance
        """
        self.client.force_authenticate(self.user_distributor_x)
        response = self.client.create_measuring_instrument(
            instrument_type="argos", serial="99999"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_can_create_measuring_instrument_if_caller_is_superuser(self):
        """
        Test that a super user can create a new measuring instrument instance
        """
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.create_measuring_instrument(
            instrument_type="argos", serial="99999"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(
            MeasuringInstrument.objects.filter(
                instrument_type="argos",
                serial="99999",
                owner=self.distributor_dc,
            ).exists()
        )

    def test_can_create_foreign_measuring_instrument_if_caller_is_superuser(
        self,
    ):
        """
        Test that a super user can create a new measuring instrument instance
        for another owner
        """
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.create_measuring_instrument(
            instrument_type="argos",
            serial="99999",
            owner=reverse(
                "v1:organizations:customer-detail",
                kwargs={"pk": self.customer_x.pk},
            ),
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(
            MeasuringInstrument.objects.filter(
                instrument_type="argos", serial="99999", owner=self.customer_x
            ).exists()
        )

    def test_can_not_create_measuring_instrument_if_serial_exists(self):
        """
        Test that a super user can not create a new measuring instrument
        instance if an instance with the same serial already exists
        """
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.create_measuring_instrument(
            instrument_type="argos", serial=self.instrument_customer_x.serial
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertIn("serial", response.data)
        self.assertEqual(response.data["serial"][0]["code"], "unique")

    def test_can_not_create_measuring_instrument_if_instrument_type_is_invalid(
        self,
    ):
        """
        Test that a super user can not create a new measuring instrument
        instance if the instrument type is not valid
        """
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.create_measuring_instrument(
            instrument_type="invalid", serial="99999"
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertIn("instrument_type", response.data)
        self.assertEqual(response.data["instrument_type"][0]["code"], "invalid_choice")

    def test_can_not_update_measuring_instrument_if_caller_is_not_superuser(
        self,
    ):
        """
        Test that a simple customer/distributor can not update a measuring
        instrument instance
        """
        self.client.force_authenticate(self.user_distributor_x)
        response = self.client.update_measuring_instrument(
            self.instrument_distributor_x.serial,
            instrument_type="argos",
            serial="99999",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_can_update_measuring_instrument_if_caller_is_superuser(self):
        """
        Test that a superuser can update any measuring instrument instance
        """
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.update_measuring_instrument(
            self.instrument_customer_x.serial,
            instrument_type="argos",
            serial="99999",
            owner=reverse(
                "v1:organizations:distributor-detail",
                kwargs={"pk": self.distributor_dc.pk},
            ),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            MeasuringInstrument.objects.filter(
                instrument_type="argos",
                serial="99999",
                owner=self.distributor_dc,
                id=self.instrument_customer_x.pk,
            ).exists()
        )

    def test_can_not_change_measuring_instrument_if_caller_is_customer(self):
        """
        Test that a simple customer can not change a measuring instrument instance
        """
        self.client.force_authenticate(self.user_customer_x)
        response = self.client.change_measuring_instrument(
            self.instrument_customer_x.serial,
            owner=reverse(
                "v1:organizations:customer-detail",
                kwargs={"pk": self.customer_x2.pk},
            ),
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_can_change_own_measuring_instrument_owner_if_caller_is_distributor(
        self,
    ):
        """
        Test that a distributor can change the owner of one of his measuring
        instrument instances to one of his customer users
        """
        self.client.force_authenticate(self.user_distributor_x)
        response = self.client.change_measuring_instrument(
            self.instrument_distributor_x.serial,
            owner=reverse(
                "v1:organizations:customer-detail",
                kwargs={"pk": self.customer_x.pk},
            ),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            MeasuringInstrument.objects.filter(
                owner=self.customer_x, id=self.instrument_distributor_x.pk
            ).exists()
        )

    def test_can_change_own_customer_measuring_instrument_owner_if_distributor(
        self,
    ):
        """
        Test that a distributor can change the owner of one of it's customer's measuring
        instrument instances to one of it's other customers
        """
        self.client.force_authenticate(self.user_distributor_x)
        response = self.client.change_measuring_instrument(
            self.instrument_customer_x.serial,
            owner=reverse(
                "v1:organizations:customer-detail",
                kwargs={"pk": self.customer_x2.pk},
            ),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            MeasuringInstrument.objects.filter(
                owner=self.customer_x2, id=self.instrument_customer_x.pk
            ).exists()
        )

    def test_can_not_change_foreign_measuring_instrument_owner_if_caller_is_distributor(
        self,
    ):
        """
        Test that a distributor can not change the owner of a foreign organizations's
        measuring instrument instance to one of it's other customers
        """
        self.client.force_authenticate(self.user_distributor_x)
        response = self.client.change_measuring_instrument(
            self.instrument_distributor_dc.serial,
            owner=reverse(
                "v1:organizations:customer-detail",
                kwargs={"pk": self.customer_x2.pk},
            ),
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    def test_cannot_change_measuring_instrument_to_foreign_owner_if_caller_distributor(
        self,
    ):
        """
        Test that a distributor can not change the owner of one of it's measuring
        instrument instance to a foreign organization
        """
        self.client.force_authenticate(self.user_distributor_x)
        response = self.client.change_measuring_instrument(
            self.instrument_distributor_x.serial,
            owner=reverse(
                "v1:organizations:customer-detail",
                kwargs={"pk": self.distributor_dc.pk},
            ),
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertIn("owner", response.data)
        self.assertEqual(response.data["owner"][0]["code"], "does_not_exist")

    def test_superuser_can_change_foreign_measuring_instrument_to_foreign_owner(
        self,
    ):
        """
        Test that a super user can change the owner of any measuring instrument instance
        to any organization
        """
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.change_measuring_instrument(
            self.instrument_customer_x.serial,
            owner=reverse(
                "v1:organizations:customer-detail",
                kwargs={"pk": self.customer_x2.pk},
            ),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            MeasuringInstrument.objects.filter(
                owner=self.customer_x2, id=self.instrument_customer_x.pk
            ).exists()
        )

    def test_can_not_change_measuring_instrument_serial_if_call_is_not_superuser(
        self,
    ):
        """
        Test that a simple customer/distributor can not change the serial of his
        measuring instrument instance
        """
        self.client.force_authenticate(self.user_distributor_x)
        response = self.client.change_measuring_instrument(
            self.instrument_distributor_x.serial, serial="99999"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            MeasuringInstrument.objects.filter(
                serial=self.instrument_distributor_x.serial,
                id=self.instrument_distributor_x.pk,
            ).exists()
        )

    def test_can_change_measuring_instrument_serial_if_caller_is_superuser(
        self,
    ):
        """
        Test that a super user can change the serial of any measuring
        instrument instance
        """
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.change_measuring_instrument(
            self.instrument_distributor_dc.serial, serial="99999"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            MeasuringInstrument.objects.filter(
                serial="99999", id=self.instrument_distributor_dc.pk
            ).exists()
        )

    @mock.patch.object(
        timezone,
        "now",
        new=mock.Mock(return_value=datetime.datetime(2023, 9, 12, tzinfo=pytz.UTC)),
    )
    def test_superuser_can_change_measuring_instrument_flat_rate_and_post_paid(
        self,
    ):
        """
        Test that a superuser can change the flatrate and the postpaid parameters
        of any measuring instrument instance
        """
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.change_measuring_instrument(
            self.instrument_distributor_x.serial,
            flat_rate_start_date="2023-09-08T00:00:00Z",
            flat_rate_end_date="2023-09-20T00:00:00Z",
            postpaid_enabled=1,
            postpaid_rate_per_hour=100,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            MeasuringInstrument.objects.filter(
                flat_rate_start_date=datetime.datetime(2023, 9, 8, tzinfo=pytz.utc),
                flat_rate_end_date=datetime.datetime(2023, 9, 20, tzinfo=pytz.utc),
                postpaid_enabled=True,
                postpaid_rate_per_hour=100,
                id=self.instrument_distributor_x.pk,
            ).exists()
        )

    @mock.patch.object(
        timezone,
        "now",
        new=mock.Mock(return_value=datetime.datetime(2023, 9, 12, tzinfo=pytz.UTC)),
    )
    def test_distributor_can_change_flat_rate_and_post_paid_for_own_customer(
        self,
    ):
        """
        Test that a distributor can change the flatrate and the postpaid parameters
        of a measuring instrument instance owned by his own customer
        """
        self.client.force_authenticate(self.user_distributor_x)
        response = self.client.change_measuring_instrument(
            self.instrument_customer_x.serial,
            flat_rate_start_date="2023-09-08T00:00:00Z",
            flat_rate_end_date="2023-09-20T00:00:00Z",
            postpaid_enabled=1,
            postpaid_rate_per_hour=100,
            confirm_flat_rate_charge=True,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            MeasuringInstrument.objects.filter(
                flat_rate_start_date=datetime.datetime(2023, 9, 8, tzinfo=pytz.utc),
                flat_rate_end_date=datetime.datetime(2023, 9, 20, tzinfo=pytz.utc),
                postpaid_enabled=True,
                postpaid_rate_per_hour=100,
                id=self.instrument_customer_x.pk,
            ).exists()
        )

    @mock.patch.object(
        timezone,
        "now",
        new=mock.Mock(return_value=datetime.datetime(2023, 9, 12, tzinfo=pytz.UTC)),
    )
    def test_distributor_cannot_change_flat_rate_of_customer_if_charge_not_confirmed(
        self,
    ):
        """
        Test that a distributor cannot change the flatrate and the postpaid parameters
        of a measuring instrument instance owned by his own customer if he/she has not
        confirmed the charge that goes along with.
        """
        self.client.force_authenticate(self.user_distributor_x)
        response = self.client.change_measuring_instrument(
            self.instrument_customer_x.serial,
            flat_rate_start_date="2023-09-08T00:00:00Z",
            flat_rate_end_date="2023-09-20T00:00:00Z",
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertIn("confirm_flat_rate_charge", response.data)
        self.assertEqual(
            response.data["confirm_flat_rate_charge"][0]["code"], "invalid"
        )

    @mock.patch.object(
        timezone,
        "now",
        new=mock.Mock(return_value=datetime.datetime(2023, 9, 22, tzinfo=pytz.UTC)),
    )
    def test_distributor_cannot_change_instrument_flat_rate_and_post_paid_if_active(
        self,
    ):
        """
        Test that a distributor cannot change the flatrate and the postpaid parameters
        of a measuring instrument instance owned by his own customer if there is a flat
        rate active for the instrument.
        """
        activate_flat_rate_start_date = datetime.datetime(2023, 9, 1, tzinfo=pytz.utc)
        activate_flat_rate_end_date = datetime.datetime(2023, 9, 30, tzinfo=pytz.utc)

        self.instrument_customer_x.flat_rate_start_date = activate_flat_rate_start_date
        self.instrument_customer_x.flat_rate_end_date = activate_flat_rate_end_date
        self.instrument_customer_x.postpaid_enabled = False
        self.instrument_customer_x.save()

        self.client.force_authenticate(self.user_distributor_x)
        response = self.client.change_measuring_instrument(
            self.instrument_customer_x.serial,
            flat_rate_start_date="2023-10-01T00:00:00Z",
            flat_rate_end_date="2023-10-31T00:00:00Z",
            confirm_flat_rate_charge=True,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.instrument_customer_x.refresh_from_db()
        self.assertEqual(
            activate_flat_rate_start_date,
            self.instrument_customer_x.flat_rate_start_date,
        )
        self.assertEqual(
            activate_flat_rate_end_date,
            self.instrument_customer_x.flat_rate_end_date,
        )

        response = self.client.change_measuring_instrument(
            self.instrument_customer_x.serial,
            postpaid_enabled=True,
            postpaid_rate_per_hour=100,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.instrument_customer_x.refresh_from_db()
        self.assertFalse(self.instrument_customer_x.postpaid_enabled)

    @mock.patch.object(
        timezone,
        "now",
        new=mock.Mock(return_value=datetime.datetime(2023, 9, 12, tzinfo=pytz.UTC)),
    )
    def test_distributor_cannot_change_flat_rate_and_post_paid_of_foreign_organization(
        self,
    ):
        """
        Test that a distributor cannot change the flatrate and the postpaid parameters
        of a measuring instrument instance owned by foreign organization
        """
        self.client.force_authenticate(self.user_distributor_x)
        response = self.client.change_measuring_instrument(
            self.instrument_distributor_dc.serial,
            flat_rate_start_date="2023-09-08T00:00:00Z",
            flat_rate_end_date="2023-09-20T00:00:00Z",
            confirm_flat_rate_charge=True,
            postpaid_enabled=1,
            postpaid_rate_per_hour=100,
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    @mock.patch.object(
        timezone,
        "now",
        new=mock.Mock(return_value=datetime.datetime(2023, 9, 12, tzinfo=pytz.UTC)),
    )
    def test_flat_rate_start_date_can_not_be_greater_flat_rate_end_date(self):
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.change_measuring_instrument(
            self.instrument_distributor_x.serial,
            flat_rate_start_date="2023-09-20T00:00:00Z",
            flat_rate_end_date="2023-09-08T00:00:00Z",
            confirm_flat_rate_charge=True,
            postpaid_enabled=False,
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertIn("flat_rate_start_date", response.data)
        self.assertEqual(
            response.data["flat_rate_start_date"][0]["code"], "exceeds_end_date"
        )

    @mock.patch.object(
        timezone,
        "now",
        new=mock.Mock(return_value=datetime.datetime(2023, 9, 12, tzinfo=pytz.UTC)),
    )
    def test_email_is_sent_when_a_distributor_changes_a_measuring_instrument_flat_rate(
        self,
    ):
        """
        Test that an email is sent to the DC billing email, when a distributor changes
        the flatrate of a measuring instrument instance owned by his own customer
        """
        self.client.force_authenticate(self.user_distributor_x)
        response = self.client.change_measuring_instrument(
            self.instrument_customer_x.serial,
            flat_rate_start_date="2023-09-08T00:00:00Z",
            flat_rate_end_date="2023-09-20T00:00:00Z",
            confirm_flat_rate_charge=True,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [accounts_settings.ACCOUNTS_BILLING_EMAIL])

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_EAGER_PROPAGATES=True)
    @mock.patch("measuring.models.MeasuringInstrument.deprovision")
    def test_can_delete_measuring_instrument_if_caller_is_superuser(
        self, deprovision_mock
    ):
        """
        Test that a super user can delete a measuring instrument instance
        """
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.delete_measuring_instrument(
            self.instrument_distributor_x.serial,
        )
        self.assertEqual(
            response.status_code, status.HTTP_204_NO_CONTENT, response.data
        )
        self.assertFalse(
            MeasuringInstrument.objects.filter(
                id=self.instrument_distributor_x.pk
            ).exists()
        )
        self.assertTrue(deprovision_mock.called)

    def test_can_not_delete_measuring_instrument_if_caller_is_not_superuser(
        self,
    ):
        """
        Test that a non super user can not delete a measuring instrument instance
        """
        self.client.force_authenticate(self.user_distributor_x)
        response = self.client.delete_measuring_instrument(
            self.instrument_distributor_x.serial,
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_delete_measuring_instrument_with_related_measurements(self):
        """
        Test that a measuring instrument instance can be deleted although measurements
        were created for this instrument
        """
        ArgosMeasurementFactory(
            data_set__measuring_instrument=self.instrument_customer_x
        )
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.delete_measuring_instrument(
            self.instrument_customer_x.serial,
        )
        self.assertEqual(
            response.status_code, status.HTTP_204_NO_CONTENT, response.data
        )

    def test_get_measuring_instrument_number_of_own_configurations_field(self):
        """
        Test that the number of configurations are returned and are set correctly
        in a measuring instrument response
        """
        # We use ARGOS instrument type
        # (Could be any other. Does not matter for the test.)
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            owner=self.user_customer_x.organization,
            set_up_provision=True,
        )
        # create two configurations for the measuring instrument with a
        # different creator
        ArgosInstrumentConfigurationFactory.create_batch(
            size=2, measuring_instrument=measuring_instrument
        )
        # create two configurations for the measuring instrument with our test user
        ArgosInstrumentConfigurationFactory.create_batch(
            size=2,
            measuring_instrument=measuring_instrument,
            creator=self.user_customer_x,
        )
        self.client.force_authenticate(self.user_customer_x)
        response = self.client.get_measuring_instrument(measuring_instrument.serial)
        self.assertIn("n_configurations", response.data)
        self.assertEqual(response.data["n_configurations"], 2)

    def test_can_decrypt_key_from_argos_file_if_caller_is_super_user(self):
        """
        Test that a superuser can decrypt an argos file header
        """
        data_path = os.path.join(os.path.dirname(__file__), "../importing/tests")
        # User creation
        user = DistributorUserFactory(is_superuser=True)
        self.client.force_authenticate(user)

        # Instrument details
        device_public_key = "".join(
            open(os.path.join(data_path, "mauspfad_device2.pub"), "r").readlines()
        )
        server_private_key = "".join(
            open(os.path.join(data_path, "mauspfad_server.key"), "r").readlines()
        )
        instrument: MeasuringInstrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            owner=user.organization,
            set_up_provision=True,
        )
        instrument.device_public_key = device_public_key
        instrument.server_private_key = server_private_key
        instrument.server_public_key = RSA.import_key(server_private_key).publickey()
        instrument.save()

        # Mauspfad key and signature
        argos_file = os.path.join(data_path, "mauspfad_signed_all_headers.argos")
        with open(argos_file, "rb") as f:
            envelope = ArgosMeasurementFileParser.parse_envelope(f).envelope

        response = self.client.measuring_instrument_decrypt_password(
            instrument.serial,
            body={
                "serial": envelope.serial,
                "key": envelope.key,
                "signature": envelope.signature,
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_can_not_decrypt_key_from_argos_file_if_caller_is_not_super_user(
        self,
    ):
        """
        Test that a superuser can decrypt an argos file header
        """
        # User creation
        self.client.force_authenticate(self.user_distributor_x)
        response = self.client.measuring_instrument_decrypt_password(
            self.instrument_distributor_x.serial,
            body={},
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_can_put_ip_address(self):
        instrument: MeasuringInstrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=self.user_customer_x.organization,
            set_up_provision__server_private_key="""-----BEGIN RSA PRIVATE KEY-----
MIIEowIBAAKCAQEAxH9qbWE/APNfYlUlR+QcL3tGZ5bDuMAY/Lm/9CZVsMdiFhJf
o04uDWQIviFOQwGgDANhh4xCs/0KWdUV97hKxT4ze7sS+Uxi6UfnEDVuaX2HoIKi
/aVV20Kp7+Z8erC787E3Jteu7zVQ9OnbANXVnLoipA0jTu41AvkgFq09L9aKnAMb
BqMot3ya845YTz446AOJNYbssS8vbrltq1kHWWOoewYMAX5XbDuJ2QTSMS2gHPpS
0rJKW3UQjbuL0fcWqX8thq1M7WooFzf8YEExO5bYlS7h2i0rjdo8H1RcTnhD7Q0r
O8GQsrs9VDZKHWVoGHzyZ1haxBo3dxn3wcI6WQIDAQABAoIBABen5pZRdpt0298D
iiVGrdVSMs57b4ej6hOELJBGNzBnky7oulvM0y192rGXt+DIPCOGGq04smURybe5
OAJRIlXu9ZVn7FJX+FvGR2fY+Y24n5CFeagt9JFHdsbwtBFfNS69fyVtd4bJH+cZ
lOnbqcegVFWfVp4E08ajsFHFPGWwPpG8yI4t7WOE3UlC0Mt/ZlDH9P63JgOlUPZc
rndiFXOPRPFx+GC4+2frT7As3xaQXDS7o3NM7kqN++GNJea/kZarBwY746x/ckHJ
Qp9kFd25wyIUW///J9qJgpv8mtgSCZBt7WOboKwDwBSkjVAOMP0hUVBNEOr3Govd
WfKnZQsCgYEA3yALbuXHEUR0w6GB0PfzUzNmELCVqDAJAZEsaPJZSXcB/VA7Q6sq
nuHQNnEwdfyFVrNR9tMgPv2smL+HxZOxEsFdG9mbo/xcnMgThkwkWsDcLvJ2LBoZ
hWoedCKIfAgi5nxgZo+kSysp/LSYmF+CmoBnqRGsE5W3qcnn+HNc54cCgYEA4XMF
t77azAMhKrBECxpO0C02CwF1N0ifGBlA9TYCchK0Mm+3pmyNX+u7JDkSXOfIHoES
tWx6B+D3q1zBo4oR+zQODGwIOe8TPbtpV+ivx/cw5IKWrnW4RdTHUnW1OnBS0EVA
ID82Igy8sLLCvp6g82qokd7/SUBZV/N3tb/Ghx8CgYAbPkxnFANEZnljUZsKKtw4
8nOp4gXD7WmMGW+0uLKSN8e0aFF0J7gigivsGdHy9gxJ08dUPd8YEd07IVewliHu
ylFWDzHjyfJ86ikIIs/ljNrVmKE5LU6kbZqeT4Ees9efENysaSmETBbqVhqzsCXA
O6FskU3TblpojtCWE2/qjQKBgFP9BNFKMbq1I8MCfabhOyFE5pA9D8zzqglRRyjS
4SBcJXNwuSsv348vg71f4Z5o3t22WiDqc5/ByKK3YJArXL2HzAAGsx3aGgHycrFE
R1Aon7dRiw8dXfPt6/+lSEmoFMHwOo6I3gLbWeQ+BFz9PZrRTlFhkRtZ9K7WTe+Q
rUYjAoGBALclhMjk6hOcr4bhWLat+kM0BORzoEATHOYZShsCON+jYBgpICL1o7il
C+Baf2Ryc0/4USrSGV3Smhy7OkH61pFNZ65xj7Bk7GJmaLAyjGCYOCoyxVHglOsi
WfKurnwW65hZVPnCflRK3l3oiaP0CKoLIAXeeLdILHqD2wDAspDn
-----END RSA PRIVATE KEY-----""",
            set_up_provision__server_public_key="""-----BEGIN PUBLIC KEY-----
MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAxH9qbWE/APNfYlUlR+Qc
L3tGZ5bDuMAY/Lm/9CZVsMdiFhJfo04uDWQIviFOQwGgDANhh4xCs/0KWdUV97hK
xT4ze7sS+Uxi6UfnEDVuaX2HoIKi/aVV20Kp7+Z8erC787E3Jteu7zVQ9OnbANXV
nLoipA0jTu41AvkgFq09L9aKnAMbBqMot3ya845YTz446AOJNYbssS8vbrltq1kH
WWOoewYMAX5XbDuJ2QTSMS2gHPpS0rJKW3UQjbuL0fcWqX8thq1M7WooFzf8YEEx
O5bYlS7h2i0rjdo8H1RcTnhD7Q0rO8GQsrs9VDZKHWVoGHzyZ1haxBo3dxn3wcI6
WQIDAQAB
-----END PUBLIC KEY-----""",
            set_up_provision__device_public_key="""-----BEGIN PUBLIC KEY-----
MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAjMnVl1l0+BueBfmspVG2
gp865Zr7sN0BvCnC74HNegyT97P6IVp+3LJZgi6fp1gFfdfjT4yS8GLqEpRwhn3l
V5rMyWW39gv/ZdrkJpDpYCM7R5UJKyX0vynJJZ6QWg3bciREZWC7G26jjJnAKove
zBJ7IvFXX0fFEuqIXvwLreI2R5tskdSUhCBtiBG8Y6ZtAPpqczlz4oe0tYlqrw/x
gDtIQvC+DUcqjft7wDDRCstN13TaH4ev/qLeRhGl9C6qrxMfpSi4t4maP+XUlV2+
XARSMKCBIm624Azmhs+RIiaQbhX1wncL2ce4Pwosmq9CvXJ3DxE/WoV2F/XJ/APJ
WwIDAQAB
-----END PUBLIC KEY-----""",
        )

        response = self.client.put_wifi_ip_address(
            instrument.serial,
            body={
                "signature": """OByrCFU/3JcYVeUSo481lqfEF3PJV4Gl16JxLY4EXt4+/k
                8KYywE8Z/P8Hybf4K4p1oBuybydq6RzRCZJw5ochqyUWaKtX2VrSB1ayHcVGyN
                DIk9pR0Ju8rKbkgAZOdwIRYDYRHnN8daHuRKUQ6TQPvhp4bxeqVRNCPUlfGdux
                siq4J3sMttUcqRkXRAMQQjX0p9eQxevAx3dh6DJrXTzZVovOqM1HXcFgaPJiN+w
                rbtPHA0ebUcfrkAjA8eDh0kA8RT+w1kTnQD6uUcQwdPDl8OqAH86U/j+btNqQVF
                7B7ocPBYAVuHTI3fTqVUUjnKApjCXhvBsdLkUd3PRyA8pw==""",
                "message": "afxHy0JoW3AG9HLjv5Hwdvy4pgwVSwbL+c13OOSkzpG50V2JxPlnLbRV53Q/CpqizEXGTmJ/5m8OgBHB57Uq/gywE/i2ZHh8JEEZjIy/+OJ5+dM87+CmvubVnGPtreSRbuMIWliRYKRCVILOzjiaayg60RhnCre28rNhkPmzeZXkGN+Oi4AvHsKOAwQHbVwaG24YW7iKiQKGcXlT4hd9GHDYLsEripltMhLj1kQfkrRrhkOCl0FJwnC5cNE6cTxbs02kwvyP8fgXjarQUz0xw5YqQkfPLXEWl/98c8WdkS6+4rfUmBKkkgvVz4PaNczfFso7L/87KeBF1NstQU+459+G92vUcxhrSEtfut0WNwIrlWEG1ljAVfN4Dq6XWMRgsXgB3dGlvylqMAWIR2dSOUSzaP7+8XQ6oWSZeCrRs41YvfPmwGDC4WlYLA3DpBI3lw3tQMrFqjK0XO8DehkuB9T/uTD1k8+q3vE7FaqheU10G7jKLpdsmQZmXPc63qBCmjgjJ5JjLW0MjPhDVPXcoC1NmJzrwcXRJ3c1mIyI8tFM0klJ1GLDa+vzAJLI3RcECo6rpgGHguFrXJpiRIz6GaDFz+nUKXtx8fwNz2G4VtIzRZ38WkAhPILsBp2iXia5B7jqnK6lefsxTQtnOpsbe0wf2DjdCvd0",  # noqa: B950
            },
        )
        instrument.refresh_from_db()
        self.assertEqual(instrument.status.external_wifi_ip_address, "200.300.400.500")
        self.assertEqual(response.status_code, 200)

    def test_can_not_put_ip_address_when_signature_is_wrong(self):
        instrument: MeasuringInstrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=self.user_customer_x.organization,
            set_up_provision=True,
        )

        response = self.client.put_wifi_ip_address(
            instrument.serial,
            body={
                "signature": "wrong",
                "message": """afxHy0JoW3AG9HLjv5Hwdvy4pgwVSwbL+c13OOS
                kzpG50V2JxPlnLbRV53Q/CpqizEXGTmJ/5m8OgBHB57Uq/gywE/i2
                ZHh8JEEZjIy/+OJ5+dM87+CmvubVnGPtreSRbuMIWliRYKRCVILOz
                jiaayg60RhnCre28rNhkPmzeZXkGN+Oi4AvHsKOAwQHbVwaG24YW7
                iKiQKGcXlT4hd9GHDYLsEripltMhLj1kQfkrRrhkOCl0FJwnC5cNE
                6cTxbs02kwvyP8fgXjarQUz0xw5YqQkfPLXEWl/98c8WdkS6+4rfU
                mBKkkgvVz4PaNczfFso7L/87KeBF1NstQU+459+G92vUcxhrSEtfu
                t0WNwIrlWEG1ljAVfN4Dq6XWMRgsXgB3dGlvylqMAWIR2dSOUSzaP
                7+8XQ6oWSZeCrRs41YvfPmwGDC4WlYLA3DpBI3lw3tQMrFqjK0XO8
                DehkuB9T/uTD1k8+q3vE7FaqheU10G7jKLpdsmQZmXPc63qBCmjgj
                J5JjLW0MjPhDVPXcoC1NmJzrwcXRJ3c1mIyI8tFM0klJ1GLDa+vzA
                JLI3RcECo6rpgGHguFrXJpiRIz6GaDFz+nUKXtx8fwNz2G4VtIzRZ
                38WkAhPILsBp2iXia5B7jqnK6lefsxTQtnOpsbe0wf2DjdCvd0""",
            },
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            'ARGOS-alt realm="device"', response.headers["WWW-Authenticate"]
        )

    def test_put_ip_address_returns_401_when_serial_not_exists(self):
        response = self.client.put_wifi_ip_address(
            "does_not_exist",
            body={
                "signature": """OByrCFU/3JcYVeUSo481lqfEF3PJV4Gl16JxLY4EXt4+/
                k8KYywE8Z/P8Hybf4K4p1oBuybydq6RzRCZJw5ochqyUWaKtX2VrSB1ayHcVG
                yNDIk9pR0Ju8rKbkgAZOdwIRYDYRHnN8daHuRKUQ6TQPvhp4bxeqVRNCPUlfG
                duxsiq4J3sMttUcqRkXRAMQQjX0p9eQxevAx3dh6DJrXTzZVovOqM1HXcFgaP
                JiN+wrbtPHA0ebUcfrkAjA8eDh0kA8RT+w1kTnQD6uUcQwdPDl8OqAH86U/j+
                btNqQVF7B7ocPBYAVuHTI3fTqVUUjnKApjCXhvBsdLkUd3PRyA8pw==""",
                "message": """afxHy0JoW3AG9HLjv5Hwdvy4pgwVSwbL+c13OOSkzpG50V2J
                xPlnLbRV53Q/CpqizEXGTmJ/5m8OgBHB57Uq/gywE/i2ZHh8JEEZjIy/+OJ5+d
                M87+CmvubVnGPtreSRbuMIWliRYKRCVILOzjiaayg60RhnCre28rNhkPmzeZXk
                GN+Oi4AvHsKOAwQHbVwaG24YW7iKiQKGcXlT4hd9GHDYLsEripltMhLj1kQfkr
                RrhkOCl0FJwnC5cNE6cTxbs02kwvyP8fgXjarQUz0xw5YqQkfPLXEWl/98c8Wd
                kS6+4rfUmBKkkgvVz4PaNczfFso7L/87KeBF1NstQU+459+G92vUcxhrSEtfut
                0WNwIrlWEG1ljAVfN4Dq6XWMRgsXgB3dGlvylqMAWIR2dSOUSzaP7+8XQ6oWSZ
                eCrRs41YvfPmwGDC4WlYLA3DpBI3lw3tQMrFqjK0XO8DehkuB9T/uTD1k8+q3v
                E7FaqheU10G7jKLpdsmQZmXPc63qBCmjgjJ5JjLW0MjPhDVPXcoC1NmJzrwcXR
                J3c1mIyI8tFM0klJ1GLDa+vzAJLI3RcECo6rpgGHguFrXJpiRIz6GaDFz+nUKX
                tx8fwNz2G4VtIzRZ38WkAhPILsBp2iXia5B7jqnK6lefsxTQtnOpsbe0wf2Djd
                Cvd0""",
            },
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            'ARGOS-alt realm="device"', response.headers["WWW-Authenticate"]
        )

    def test_put_ip_address_returns_401_when_device_is_not_provisioned(self):
        instrument: MeasuringInstrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=self.user_customer_x.organization,
        )
        response = self.client.put_wifi_ip_address(
            instrument.serial,
            body={
                "signature": """OByrCFU/3JcYVeUSo481lqfEF3PJV4Gl16JxLY4EXt4+/
                k8KYywE8Z/P8Hybf4K4p1oBuybydq6RzRCZJw5ochqyUWaKtX2VrSB1ayHcVG
                yNDIk9pR0Ju8rKbkgAZOdwIRYDYRHnN8daHuRKUQ6TQPvhp4bxeqVRNCPUlfG
                duxsiq4J3sMttUcqRkXRAMQQjX0p9eQxevAx3dh6DJrXTzZVovOqM1HXcFgaP
                JiN+wrbtPHA0ebUcfrkAjA8eDh0kA8RT+w1kTnQD6uUcQwdPDl8OqAH86U/j+
                btNqQVF7B7ocPBYAVuHTI3fTqVUUjnKApjCXhvBsdLkUd3PRyA8pw==""",
                "message": """afxHy0JoW3AG9HLjv5Hwdvy4pgwVSwbL+c13OOSkzpG50V2J
                xPlnLbRV53Q/CpqizEXGTmJ/5m8OgBHB57Uq/gywE/i2ZHh8JEEZjIy/+OJ5+d
                M87+CmvubVnGPtreSRbuMIWliRYKRCVILOzjiaayg60RhnCre28rNhkPmzeZXk
                GN+Oi4AvHsKOAwQHbVwaG24YW7iKiQKGcXlT4hd9GHDYLsEripltMhLj1kQfkr
                RrhkOCl0FJwnC5cNE6cTxbs02kwvyP8fgXjarQUz0xw5YqQkfPLXEWl/98c8Wd
                kS6+4rfUmBKkkgvVz4PaNczfFso7L/87KeBF1NstQU+459+G92vUcxhrSEtfut
                0WNwIrlWEG1ljAVfN4Dq6XWMRgsXgB3dGlvylqMAWIR2dSOUSzaP7+8XQ6oWSZ
                eCrRs41YvfPmwGDC4WlYLA3DpBI3lw3tQMrFqjK0XO8DehkuB9T/uTD1k8+q3v
                E7FaqheU10G7jKLpdsmQZmXPc63qBCmjgjJ5JjLW0MjPhDVPXcoC1NmJzrwcXR
                J3c1mIyI8tFM0klJ1GLDa+vzAJLI3RcECo6rpgGHguFrXJpiRIz6GaDFz+nUKX
                tx8fwNz2G4VtIzRZ38WkAhPILsBp2iXia5B7jqnK6lefsxTQtnOpsbe0wf2Djd
                Cvd0""",
            },
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            'ARGOS-alt realm="device"', response.headers["WWW-Authenticate"]
        )

    def test_put_ip_address_returns_400_when_body_field_is_missing(self):
        instrument: MeasuringInstrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=self.user_customer_x.organization,
        )
        response = self.client.put_wifi_ip_address(
            instrument.serial,
            body={
                "signature": """OByrCFU/3JcYVeUSo481lqfEF3PJV4Gl16JxLY4EXt4+/
                k8KYywE8Z/P8Hybf4K4p1oBuybydq6RzRCZJw5ochqyUWaKtX2VrSB1ayHcVG
                yNDIk9pR0Ju8rKbkgAZOdwIRYDYRHnN8daHuRKUQ6TQPvhp4bxeqVRNCPUlfG
                duxsiq4J3sMttUcqRkXRAMQQjX0p9eQxevAx3dh6DJrXTzZVovOqM1HXcFgaP
                JiN+wrbtPHA0ebUcfrkAjA8eDh0kA8RT+w1kTnQD6uUcQwdPDl8OqAH86U/j+
                btNqQVF7B7ocPBYAVuHTI3fTqVUUjnKApjCXhvBsdLkUd3PRyA8pw==""",
            },
        )
        self.assertEqual(response.status_code, 400)

    @mock.patch(
        "django.utils.timezone.now",
        mock.Mock(return_value=datetime.datetime(2021, 4, 1, tzinfo=pytz.UTC)),
    )
    @mock.patch("time.time", mock.MagicMock(return_value=1630670052))
    def test_can_export_csv(self):
        """
        Test that a superuser can export all measuring instruments as csv
        """
        user = CustomerUserFactory(is_superuser=True)
        self.client.force_authenticate(user)
        response = self.client.download_measuring_instruments_csv_export()
        self.assertEqual(status.HTTP_200_OK, response.status_code)
        expected_file_url = (
            "/media/measuring-instruments"
            "/exports/csv/1630670052/measuring_instruments_20210401000000.csv"
        )
        self.assertEqual(
            response.wsgi_request.build_absolute_uri(expected_file_url),
            response.data["file_url"],
        )


class MeasuringInstrumentsArgosAPITests(APITestCase):
    """
    Test suite for `measuring.MeasuringInstrument` API endpoints
    with `instrument_type` set to 'argos'
    """

    client_class = MeasuringAPIClient

    def test_instrument_argos_response_includes_nested_status_and_configurations_link(
        self,
    ):
        """
        Test that nested ARGOS status and link to configurations is in a response
        for getting a ARGOS measuring instrument
        """
        user = CustomerUserFactory()
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            owner=user.organization,
            set_up_provision=True,
        )
        self.client.force_authenticate(user)
        response = self.client.get_measuring_instrument(measuring_instrument.serial)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("status", response.data)

        teltonika_rms_info = measuring_instrument.status.teltonika_rms_info
        exp_response_status_data = {
            "wifi_ssid": measuring_instrument.status.wifi_ssid,
            "wifi_password": measuring_instrument.status.wifi_password,
            "operation_mode": ArgosMeasuringInstrumentOperationMode.MOBILE.value,
            "system_version": "",
            "external_wifi_ssid": None,
            "external_wifi_ip_address": None,
            "has_teltonika_rms_support": (
                measuring_instrument.status.has_teltonika_rms_support
            ),
            "teltonika": {
                "teltonika_rms_connect_url": teltonika_rms_info
                and teltonika_rms_info.rms_connect_info.connect_url,
                "teltonika_rms_password": teltonika_rms_info
                and teltonika_rms_info.rms_connect_info.password,
                "teltonika_rms_connect_expiry": teltonika_rms_info
                and teltonika_rms_info.rms_connect_info.connect_end_time.isoformat(),
            },
        }

        self.assertDictEqual(response.data["status"], exp_response_status_data)
        self.assertIn("configurations", response.data)
        self.assertEqual(
            response.data["configurations"],
            response.wsgi_request.build_absolute_uri(
                reverse(
                    "v1:measuring:measuring-instruments-argos-configurations-list",
                    kwargs={"measuring_instrument_serial": measuring_instrument.serial},
                )
            ),
        )

    def test_measuring_instrument_argos_response_status_not_set_if_provision_not_set_up(
        self,
    ):
        """
        Test that nested ARGOS status is empty in ARGOS measuring instrument response
        if the provision has not been set up
        """
        user = CustomerUserFactory()
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            owner=user.organization,
        )
        self.client.force_authenticate(user)
        response = self.client.get_measuring_instrument(measuring_instrument.serial)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("status", response.data)
        self.assertEqual(response.data["status"], None)

    def test_instrument_argos_response_includes_jetpack_and_jetson_version_if_superuser(
        self,
    ):
        """
        Test that jetpack and jetson version is in in a response for getting a ARGOS
        measuring instrument when the caller is a super user
        """
        user = DistributorUserFactory(is_superuser=True)
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            owner=user.organization,
            set_up_provision=True,
        )
        self.client.force_authenticate(user)
        response = self.client.get_measuring_instrument(measuring_instrument.serial)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("status", response.data)
        self.assertIn("jetson_version", response.data["status"])
        self.assertIn("jetpack_version", response.data["status"])
        self.assertEqual(
            response.data["status"]["jetson_version"],
            measuring_instrument.status.jetson_version,
        )
        self.assertEqual(
            response.data["status"]["jetpack_version"],
            measuring_instrument.status.jetpack_version,
        )

    def test_instrument_argos_response_has_default_gui_admin_pwd_and_user_if_superuser(
        self,
    ):
        """
        Test that the default gui admin password / username field is in a response
        for getting a ARGOS measuring instrument when the caller is a super user
        """
        user = DistributorUserFactory(is_superuser=True)
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            owner=user.organization,
            set_up_provision=True,
        )
        self.client.force_authenticate(user)
        response = self.client.get_measuring_instrument(measuring_instrument.serial)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("status", response.data)
        self.assertIn("default_gui_admin_password", response.data["status"])
        self.assertIn("default_gui_admin_username", response.data["status"])
        self.assertTrue(len(response.data["status"]["default_gui_admin_password"]))
        self.assertEqual(
            response.data["status"]["default_gui_admin_password"],
            measuring_instrument.argos_status.default_gui_admin_password,
        )

    def test_instrument_argos_response_excludes_default_gui_admin_password_if_user(
        self,
    ):
        """
        Test that the default gui admin password field is in not present in
        response for getting a ARGOS measuring instrument when the caller is a user
        """
        user = CustomerUserFactory()
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            owner=user.organization,
            set_up_provision=True,
        )
        self.client.force_authenticate(user)
        response = self.client.get_measuring_instrument(measuring_instrument.serial)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("status", response.data)
        self.assertNotIn("default_gui_admin_password", response.data["status"])
        self.assertNotIn("default_gui_admin_username", response.data["status"])

    def test_instrument_argos_response_contains_system_user_pwd_if_superuser(
        self,
    ):
        """
        Test that the system_user_password is in the response when user is a superuser
        """
        user = DistributorUserFactory(is_superuser=True)
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            owner=user.organization,
            set_up_provision__system_user_password="my_system_pw",
        )
        self.client.force_authenticate(user)
        response = self.client.get_measuring_instrument(measuring_instrument.serial)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.assertIn("system_user_password", response.data["status"])
        self.assertEqual(
            response.data["status"]["system_user_password"], "my_system_pw"
        )

    def test_measuring_instrument_argos_response_excludes_system_user_pwd_if_user(
        self,
    ):
        """
        Test that the system_user_password is in the response when user is a super user
        """
        user = CustomerUserFactory()
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            owner=user.organization,
            set_up_provision=True,
        )
        self.client.force_authenticate(user)
        response = self.client.get_measuring_instrument(measuring_instrument.serial)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.assertNotIn("system_user_password", response.data["status"])


class MeasuringInstrumentsAirGreenAPITests(APITestCase):
    """
    Test suite for `measuring.MeasuringInstrument` API endpoints
    with `instrument_type` set to 'airgreen'
    """

    client_class = MeasuringAPIClient

    @mock.patch(
        "measuring.models.reverse_geocode",
        autospec=True,
        return_value={
            "city": "Kerpen",
            "country_code": "DE",
            "postal_code": "50170",
            "region": "Rhein-Erft-Kreis",
            "street": "Heinrich-Hertz-StraÃŸe",
        },
    )
    @mock.patch(
        "django.utils.timezone.now",
        mock.Mock(return_value=datetime.datetime(2022, 3, 24, tzinfo=pytz.UTC)),
    )
    def test_update_airgreen_location(self, download_address_mock):
        user = CustomerUserFactory(permissions=["can_create_airgreen_measurement"])
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type=AIR_GREEN_INSTRUMENT_TYPE,
            owner=user.organization,
        )
        self.client.force_authenticate(user)
        response = self.client.measuring_instrument_update_airgreen_location(
            measuring_instrument.serial,
            coordinates={
                "longitude": 9.993682,
                "latitude": 53.551085,
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        measuring_site = MeasuringSite.objects.get(
            coordinates=Point(9.993682, 53.551085),
            creator=None,
            owner=measuring_instrument.owner,
        )

        measurement = AirGreenMeasurement.objects.get(
            coordinates=Point(9.993682, 53.551085),
            owner=measuring_instrument.owner,
            measuring_site=measuring_site,
        )

        self.assertEqual(download_address_mock.call_count, 1)
        self.assertEqual(timezone.now(), measurement.data_start)
        self.assertEqual(
            measuring_instrument, measurement.data_set.measuring_instrument
        )

    def test_can_not_update_airgreen_location_if_not_has_permissions(self):
        user = CustomerUserFactory(is_superuser=True)
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type=AIR_GREEN_INSTRUMENT_TYPE,
            owner=user.organization,
        )
        self.client.force_authenticate(user)
        response = self.client.measuring_instrument_update_airgreen_location(
            measuring_instrument.serial,
            coordinates={
                "longitude": 9.993682,
                "latitude": 53.551085,
            },
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    @mock.patch(
        "measuring.models.reverse_geocode",
        autospec=True,
        return_value={
            "city": "Kerpen",
            "country_code": "DE",
            "postal_code": "50170",
            "region": "Rhein-Erft-Kreis",
            "street": "Heinrich-Hertz-StraÃŸe",
        },
    )
    def test_non_user_can_update_airgreen_location_if_token_has_permissions(
        self, download_address_mock
    ):
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type=AIR_GREEN_INSTRUMENT_TYPE
        )
        token = AccessToken()
        token[JwtClaims.PERMISSIONS] = ["can_create_airgreen_measurement"]
        self.client.force_authenticate_token(token)
        response = self.client.measuring_instrument_update_airgreen_location(
            measuring_instrument.serial,
            coordinates={
                "longitude": 9.993682,
                "latitude": 53.551085,
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    @mock.patch(
        "measuring.models.reverse_geocode",
        autospec=True,
        return_value={
            "city": "Kerpen",
            "country_code": "DE",
            "postal_code": "50170",
            "region": "Rhein-Erft-Kreis",
            "street": "Heinrich-Hertz-StraÃŸe",
        },
    )
    def test_update_airgreen_location_not_recreating_existing_measurement(
        self, download_address_mock
    ):
        user = CustomerUserFactory(permissions=["can_create_airgreen_measurement"])
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type=AIR_GREEN_INSTRUMENT_TYPE,
            owner=user.organization,
        )
        existing_coordinates = {
            "longitude": 9.993682,
            "latitude": 53.551085,
        }
        AirGreenMeasurement.objects.create_for_measuring_instrument(
            measuring_instrument,
            Point(
                existing_coordinates["longitude"],
                existing_coordinates["latitude"],
            ),
        )

        self.assertEqual(1, AirGreenMeasurement.objects.count())

        self.client.force_authenticate(user)
        response = self.client.measuring_instrument_update_airgreen_location(
            measuring_instrument.serial,
            coordinates={
                "longitude": existing_coordinates["longitude"] + 0.0001,
                "latitude": existing_coordinates["latitude"],
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(1, AirGreenMeasurement.objects.count())
        self.assertEqual(download_address_mock.call_count, 0)


class MeasuringSitesAPITests(APITestCase):
    """
    Test suite for `measuring.MeasuringSite` API endpoints
    """

    client_class = MeasuringAPIClient

    def test_can_list_only_own_measuring_sites_if_caller_is_not_superuser(self):
        """
        Test that a non super user can query only his own measuring sites
        """
        user = CustomerUserFactory()
        MeasuringSiteFactory.create_batch(size=2, creator=user)
        self.client.force_authenticate(user)
        response = self.client.get_measuring_sites()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data), 2)

    def test_can_list_all_measuring_sites_if_caller_is_superuser(self):
        """
        Test that a super user can query all measuring sites
        """
        superuser = DistributorUserFactory(is_superuser=True)
        MeasuringSiteFactory.create_batch(size=3)
        self.client.force_authenticate(superuser)
        response = self.client.get_measuring_sites()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data), 3)

    def test_measuring_sites_list_response_includes_amount_of_measurements(
        self,
    ):
        """
        Test that the response of measuring sites include the amount of measurements
        per instance
        """
        user = CustomerUserFactory()
        ArgosMeasurementFactory.create_batch(
            size=2,
            creator=user,
            measuring_site=MeasuringSiteFactory(creator=user),
        )
        self.client.force_authenticate(user)
        response = self.client.get_measuring_sites()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data[0].get("amountMeasurements"), 2)

    def test_can_get_own_measuring_site_if_caller_is_not_superuser(self):
        """
        Test that a non super user can query one of his own measuring sites
        """
        site = MeasuringSiteFactory()
        self.client.force_authenticate(site.creator)
        response = self.client.get_measuring_site(site.id)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_can_not_get_foreign_measuring_site_if_caller_is_not_superuser(
        self,
    ):
        """
        Test that a non super user can not query one of a foreign owner's
        measuring sites
        """
        user = CustomerUserFactory()
        foreign_site = MeasuringSiteFactory()
        self.client.force_authenticate(user)
        response = self.client.get_measuring_site(foreign_site.id)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    def test_can_get_foreign_measuring_site_if_caller_is_superuser(self):
        """
        Test that a super user can query one of a foreign owner's measuring sites
        """
        superuser = DistributorUserFactory(is_superuser=True)
        foreign_site = MeasuringSiteFactory()
        self.client.force_authenticate(superuser)
        response = self.client.get_measuring_site(foreign_site.id)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_get_measuring_site_response_fields(self):
        """
        Test fields in a response for getting a measuring site
        """
        user = CustomerUserFactory()
        site = MeasuringSiteFactory(creator=user)
        measurement = ArgosMeasurementFactory(creator=user, measuring_site=site)
        self.client.force_authenticate(user)
        response = self.client.get_measuring_site(site.id)
        self.assertEqual(
            response.data,
            {
                "id": site.id,
                "url": response.wsgi_request.build_absolute_uri(
                    reverse(
                        "v1:measuring:measuring-site-detail",
                        kwargs={"pk": site.id},
                    )
                ),
                "name": site.name,
                "address": OrderedDict(
                    (
                        (
                            "street",
                            site.address_street,
                        ),
                        (
                            "postal_code",
                            site.address_postal_code,
                        ),
                        (
                            "city",
                            site.address_city,
                        ),
                        (
                            "region",
                            site.address_region,
                        ),
                        (
                            "country_code",
                            site.address_country_code,
                        ),
                    )
                ),
                "coordinates": OrderedDict(
                    (
                        (
                            "longitude",
                            site.coordinates.x,
                        ),
                        (
                            "latitude",
                            site.coordinates.y,
                        ),
                    )
                ),
                "creator": response.wsgi_request.build_absolute_uri(
                    reverse("v1:accounts:user-detail", kwargs={"pk": user.pk})
                ),
                "owner": response.wsgi_request.build_absolute_uri(
                    reverse(
                        "v1:organizations:customer-detail",
                        kwargs={"pk": user.organization.pk},
                    )
                ),
                "measurements": [
                    response.wsgi_request.build_absolute_uri(
                        reverse(
                            "v1:measuring:measurement-detail",
                            kwargs={"pk": measurement.pk},
                        )
                    ),
                ],
                "instrument_types": ["argos"],
            },
        )

    def test_measuring_site_name_equals_address_or_coordinates_if_name_is_empty(
        self,
    ):
        """
        Test that measuring site name equals the address in case the address
        is not empty or the coordinates  if the name is empty
        """
        site = MeasuringSiteFactory()
        self.client.force_authenticate(site.creator)

        site.name = ""
        site.address_street = "Central City Plaza"
        site.address_postal_code = "74912"
        site.address_city = "Central City"
        site.save()
        response = self.client.get_measuring_site(site.id)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        exp_name = "Central City Plaza, 74912 Central City"
        self.assertEqual(response.data["name"], exp_name)
        self.assertTrue(
            MeasuringSite.objects.filter(id=site.pk, name=exp_name).exists()
        )

        site.name = ""
        site.address_street = ""
        site.address_postal_code = ""
        site.address_city = ""
        site.coordinates = Point(1, 1)
        site.save()
        response = self.client.get_measuring_site(site.id)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        exp_name = "1.0, 1.0"
        self.assertEqual(response.data["name"], exp_name)
        self.assertTrue(
            MeasuringSite.objects.filter(id=site.pk, name=exp_name).exists()
        )

    def test_can_create_measuring_site_and_response_fields(self):
        """
        Test that a user can create a new measuring site instance and that it has the
        correct response
        """
        user = CustomerUserFactory()
        self.client.force_authenticate(user)
        response = self.client.create_measuring_site(
            name="Customer X Site 2",
            coordinates={
                "longitude": 9.993682,
                "latitude": 53.551085,
            },
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(
            MeasuringSite.objects.filter(
                name="Customer X Site 2",
                coordinates=Point(9.993682, 53.551085),
                creator=user,
                owner=user.organization,
            ).exists()
        )
        self.assertEqual(
            list(response.data.keys()),
            [
                "id",
                "url",
                "name",
                "address",
                "coordinates",
                "creator",
                "owner",
            ],
        )

    def test_can_create_measuring_site_with_address(self):
        """
        Test that a user can create a new measuring site instance with
        address information
        """
        user = CustomerUserFactory()
        self.client.force_authenticate(user)
        response = self.client.create_measuring_site(
            name="Customer X Site 2",
            address={
                "postal_code": "00000",
                "city": "Nowhere",
                "country_code": "DE",
                "street": "Nevada Street 10",
            },
            coordinates={
                "longitude": 9.993682,
                "latitude": 53.551085,
            },
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(
            MeasuringSite.objects.filter(
                name="Customer X Site 2",
                address_postal_code="00000",
                address_city="Nowhere",
                address_country_code="DE",
                address_street="Nevada Street 10",
                coordinates=Point(9.993682, 53.551085),
                creator=user,
                owner=user.organization,
            ).exists()
        )

    @mock.patch("measuring.tasks.download_measuring_site_static_map.delay")
    def test_create_measuring_site_runs_static_map_download(
        self, download_measuring_site_static_map_mock
    ):
        """
        Test that the `download_measuring_site_static_map` celery task is executed
        when a new measuring site is created
        """
        user = CustomerUserFactory()
        self.client.force_authenticate(user)
        response = self.client.create_measuring_site(
            name="Customer X Site 2",
            coordinates={
                "longitude": 9.993682,
                "latitude": 53.551085,
            },
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(download_measuring_site_static_map_mock.called)

    @mock.patch("measuring.tasks.download_measuring_site_static_map.delay")
    def test_change_measuring_site_coordinates_runs_static_map_download(
        self, download_measuring_site_static_map_mock
    ):
        """
        Test that the `download_measuring_site_static_map` celery task is executed
        when a measuring site's coordinates changed
        """
        user = CustomerUserFactory()
        site = MeasuringSiteFactory(creator=user)
        self.client.force_authenticate(user)
        response = self.client.change_measuring_site(
            site.pk,
            coordinates={
                "longitude": 9.993682,
                "latitude": 53.551085,
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(download_measuring_site_static_map_mock.called)

    @mock.patch("measuring.tasks.download_measuring_site_static_map.delay")
    def test_change_measuring_site_wo_changing_coordinates_not_runs_static_map_download(
        self, download_measuring_site_static_map_mock
    ):
        """
        Test that the `download_measuring_site_static_map` celery task is not executed
        when a measuring site is changed but coordinates changed not
        """
        user = CustomerUserFactory()
        site = MeasuringSiteFactory(creator=user, static_map__data=b"")
        self.client.force_authenticate(user)
        response = self.client.change_measuring_site(
            site.pk,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertFalse(download_measuring_site_static_map_mock.called)

    def test_can_not_create_foreign_measuring_site_if_caller_is_not_superuser(
        self,
    ):
        """
        Test that a non super user can not create a new measuring site instance for
        another organization
        """
        user = CustomerUserFactory()
        foreign_customer = CustomerFactory()
        self.client.force_authenticate(user)
        response = self.client.create_measuring_site(
            name="Customer X Site 2",
            coordinates={
                "longitude": 9.993682,
                "latitude": 53.551085,
            },
            owner=reverse(
                "v1:organizations:distributor-detail",
                kwargs={"pk": foreign_customer.pk},
            ),
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(
            MeasuringSite.objects.filter(
                name="Customer X Site 2",
                coordinates=Point(9.993682, 53.551085),
                owner=user.organization,
            ).exists()
        )

    def test_can_create_foreign_measuring_site_if_caller_is_superuser(self):
        """
        Test that a super user can create a new measuring site instance for
        another organization
        """
        superuser = DistributorUserFactory(is_superuser=True)
        foreign_customer = CustomerFactory()
        self.client.force_authenticate(superuser)
        response = self.client.create_measuring_site(
            name="Customer X Site 2",
            coordinates={
                "longitude": 9.993682,
                "latitude": 53.551085,
            },
            owner=reverse(
                "v1:organizations:customer-detail",
                kwargs={"pk": foreign_customer.pk},
            ),
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(
            MeasuringSite.objects.filter(
                name="Customer X Site 2",
                coordinates=Point(9.993682, 53.551085),
                owner=foreign_customer,
            ).exists()
        )

    def test_can_not_create_measuring_site_if_coordinates_exist(self):
        """
        Test that a measuring site can not be created if the coordinates already exist
        """
        user = CustomerUserFactory()
        site = MeasuringSiteFactory(creator=user)
        self.client.force_authenticate(user)
        response = self.client.create_measuring_site(
            name="Customer X Site 2",
            coordinates={
                "longitude": site.coordinates.x,
                "latitude": site.coordinates.y,
            },
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertIn("non_field_errors", response.data)
        self.assertEqual(response.data["non_field_errors"][0]["code"], "unique")

    def test_can_not_update_measuring_site_if_caller_is_not_superuser(self):
        """
        Test that a non super user can not update a measuring site instance
        """
        user = CustomerUserFactory()
        site = MeasuringSiteFactory(creator=user)
        self.client.force_authenticate(user)
        response = self.client.update_measuring_site(
            site.id,
            name="Test",
            coordinates={
                "longitude": 9.993682,
                "latitude": 53.551085,
            },
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_can_update_measuring_site_if_caller_is_superuser_and_response_fields(
        self,
    ):
        """
        Test that a super user can update any measuring site instance and that it
        has the correct response
        """
        superuser = DistributorUserFactory(is_superuser=True)
        site = MeasuringSiteFactory()
        self.client.force_authenticate(superuser)
        response = self.client.update_measuring_site(
            site.pk,
            name="Test",
            coordinates={
                "longitude": 9.993682,
                "latitude": 53.551085,
            },
            owner=reverse(
                "v1:organizations:distributor-detail",
                kwargs={"pk": superuser.organization.pk},
            ),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            MeasuringSite.objects.filter(
                name="Test",
                coordinates=Point(9.993682, 53.551085),
                owner=superuser.organization,
                id=site.pk,
            ).exists()
        )
        self.assertEqual(
            list(response.data.keys()),
            [
                "id",
                "url",
                "name",
                "address",
                "coordinates",
                "creator",
                "owner",
                "measurements",
            ],
        )

    def test_can_change_measuring_site_and_response_fields(self):
        """
        Test that a user can change a measuring site instance and that it
        has the correct response fields
        """
        site = MeasuringSiteFactory()
        self.client.force_authenticate(site.creator)
        response = self.client.change_measuring_site(site.pk, name="New Name")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            MeasuringSite.objects.filter(id=site.pk, name="New Name").exists()
        )
        self.assertEqual(
            list(response.data.keys()),
            [
                "id",
                "url",
                "name",
                "address",
                "coordinates",
                "creator",
                "owner",
                "measurements",
            ],
        )

    def test_can_change_measuring_site_address(self):
        """
        Test that a user can change a measuring site instance and that it
        has the correct response fields
        """
        site = MeasuringSiteFactory()
        self.client.force_authenticate(site.creator)
        response = self.client.change_measuring_site(
            site.pk,
            address={
                "postal_code": "00000",
                "city": "Nowhere",
                "country_code": "DE",
                "region": "Unknown",
                "street": "Nevada Street 10",
            },
            name="New Name",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            MeasuringSite.objects.filter(
                id=site.pk,
                address_postal_code="00000",
                address_city="Nowhere",
                address_country_code="DE",
                address_region="Unknown",
                address_street="Nevada Street 10",
                name="New Name",
            ).exists()
        )

    def test_can_not_change_measuring_site_owner_if_caller_is_not_superuser(
        self,
    ):
        """
        Test that a non super user can not change the owner of a measuring site instance
        """
        user = CustomerUserFactory()
        foreign_customer = CustomerFactory()
        site = MeasuringSiteFactory(creator=user)
        self.client.force_authenticate(user)
        response = self.client.change_measuring_site(
            site.pk,
            owner=reverse(
                "v1:organizations:distributor-detail",
                kwargs={"pk": foreign_customer.pk},
            ),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            MeasuringSite.objects.filter(id=site.pk, owner=user.organization).exists()
        )

    def test_can_not_change_foreign_measuring_site_if_caller_is_not_superuser(
        self,
    ):
        """
        Test that a non super user can not change a foreign measuring site instance
        """
        user = CustomerUserFactory()
        foreign_site = MeasuringSiteFactory()
        self.client.force_authenticate(user)
        response = self.client.change_measuring_site(foreign_site.pk, name="New Name")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    def test_can_change_foreign_measuring_site_if_caller_is_superuser(self):
        """
        Test that a super user can change a foreign measuring site instance
        """
        superuser = DistributorUserFactory(is_superuser=True)
        foreign_site = MeasuringSiteFactory()
        self.client.force_authenticate(superuser)
        response = self.client.change_measuring_site(
            foreign_site.pk,
            name="New Name",
            owner=reverse(
                "v1:organizations:distributor-detail",
                kwargs={"pk": superuser.organization.pk},
            ),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            MeasuringSite.objects.filter(
                id=foreign_site.pk,
                name="New Name",
                owner=superuser.organization,
            ).exists()
        )

    @mock.patch("measuring.views.delete_measuring_site.delay")
    def test_can_delete_measuring_site_if_caller_is_owner(
        self, mock_delete_measuring_site
    ):
        """
        Test that a user can delete his measuring site instance
        """
        site = MeasuringSiteFactory()
        self.client.force_authenticate(site.creator)
        response = self.client.delete_measuring_site(
            site.pk,
        )
        self.assertEqual(
            response.status_code, status.HTTP_204_NO_CONTENT, response.data
        )
        self.assertTrue(MeasuringSite.objects.filter(id=site.pk).exists())
        site.refresh_from_db()
        self.assertTrue(site.is_being_deleted)
        self.assertTrue(mock_delete_measuring_site.called)

    def test_can_not_delete_foreign_measuring_site_if_caller_is_not_superuser(
        self,
    ):
        """
        Test that a non super user can not delete a foreign measuring site instance
        """
        user = CustomerUserFactory()
        foreign_site = MeasuringSiteFactory()
        self.client.force_authenticate(user)
        response = self.client.delete_measuring_site(
            foreign_site.pk,
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    @mock.patch("measuring.views.delete_measuring_site.delay")
    def test_can_delete_foreign_measuring_site_if_caller_is_superuser(
        self, mock_delete_measuring_site
    ):
        """
        Test that a super user can delete a foreign measuring site instance
        """
        superuser = DistributorUserFactory(is_superuser=True)
        foreign_site = MeasuringSiteFactory()
        self.client.force_authenticate(superuser)
        response = self.client.delete_measuring_site(
            foreign_site.pk,
        )
        self.assertEqual(
            response.status_code, status.HTTP_204_NO_CONTENT, response.data
        )
        # User access to measuring site is revoked immediately
        response = self.client.get_measuring_site(foreign_site.id)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)
        # But MeasuringSite is still present in the DB and is in the deletion process
        self.assertTrue(MeasuringSite.objects.filter(id=foreign_site.pk).exists())
        foreign_site.refresh_from_db()
        self.assertTrue(foreign_site.is_being_deleted)
        self.assertTrue(mock_delete_measuring_site.called)

    @mock.patch("measuring.tasks.delete_measuring_site.delay")
    def test_deletion_is_being_executed_in_background(
        self, mocked_delete_measuring_site
    ):
        """
        Test that a user can delete his measurement site instance
        and it is being executed in the background.
        """
        site = MeasuringSiteFactory()
        self.client.force_authenticate(site.creator)
        response = self.client.delete_measuring_site(
            site.pk,
        )
        self.assertEqual(
            response.status_code, status.HTTP_204_NO_CONTENT, response.data
        )
        site.refresh_from_db()
        self.assertTrue(site.is_being_deleted)
        self.assertTrue(MeasuringSite.objects.filter(id=site.pk).exists())
        self.assertTrue(mocked_delete_measuring_site.called)


class MeasurementsAPITestsResponseFieldsMixin(object):
    assertEqual: typing.Callable

    def _test_response_fields(
        self,
        response_data,
        wsgi_request,
        *,
        measurement,
        user,
        instrument=None,
        extra_fields=None,
        data_set_extra_fields=None,
    ):
        if extra_fields is None:
            extra_fields = set()
        if data_set_extra_fields is None:
            data_set_extra_fields = set()

        default_fields = {
            "id",
            "url",
            "instrument_type",
            "name",
            "data_start",
            "data_end",
            "coordinates",
            "measuring_site",
            "measuring_site_id",
            "snapshot",
            "direction_names",
            "creator",
            "owner",
            "is_accepted",
            "data_is_speed_measured",
            "data_count",
            "is_merge",
            "is_merge_valid",
            "data_is_stale",
            "remark",
        }

        self.assertEqual(set(response_data), default_fields | extra_fields)
        self.assertEqual(response_data["id"], measurement.id)
        self.assertEqual(
            response_data["url"],
            wsgi_request.build_absolute_uri(
                reverse(
                    f"v1:measuring:{measurement.instrument_type}-measurement-detail",
                    kwargs={"pk": measurement.id},
                )
            ),
        )
        self.assertEqual(response_data["instrument_type"], measurement.instrument_type)
        self.assertEqual(response_data["name"], measurement.measuring_site.name)
        self.assertEqual(
            response_data["data_start"],
            (
                None
                if measurement.data_start is None
                else measurement.data_start.isoformat().replace("+00:00", "Z")
            ),
        )
        self.assertEqual(
            response_data["data_end"],
            (
                None
                if measurement.data_end is None
                else measurement.data_end.isoformat().replace("+00:00", "Z")
            ),
        )
        self.assertEqual(
            response_data["coordinates"],
            OrderedDict(
                (
                    (
                        "longitude",
                        measurement.coordinates.x,
                    ),
                    (
                        "latitude",
                        measurement.coordinates.y,
                    ),
                )
            ),
        )
        self.assertEqual(response_data["direction_names"], measurement.direction_names)
        self.assertEqual(
            response_data["snapshot"],
            {
                "url": None,
                "width": None,
                "height": None,
            },
        )
        self.assertEqual(
            response_data["measuring_site"],
            wsgi_request.build_absolute_uri(
                reverse(
                    "v1:measuring:measuring-site-detail",
                    kwargs={"pk": measurement.measuring_site.pk},
                )
            ),
        )
        self.assertEqual(
            response_data["measuring_site_id"], measurement.measuring_site.pk
        )
        self.assertEqual(
            response_data["creator"],
            wsgi_request.build_absolute_uri(
                reverse("v1:accounts:user-detail", kwargs={"pk": user.pk})
            ),
        )
        self.assertEqual(
            response_data["owner"],
            wsgi_request.build_absolute_uri(
                reverse(
                    f"v1:organizations:{user.organization.role_name}-detail",
                    kwargs={"pk": user.organization.pk},
                )
            ),
        )
        self.assertEqual(response_data["is_accepted"], measurement.is_accepted)
        self.assertEqual(
            response_data["data_is_speed_measured"],
            measurement.data_is_speed_measured,
        )
        self.assertEqual(response_data["data_count"], measurement.data_count)
        self.assertEqual(response_data["is_merge"], measurement.is_merge)
        self.assertEqual(response_data["is_merge_valid"], measurement.is_merge_valid)
        self.assertEqual(response_data["data_is_stale"], measurement.data_is_stale)

        if "data_sets" not in extra_fields:
            return

        self.assertEqual(len(response_data["data_sets"]), 1)
        resp_data_set = response_data["data_sets"][0]

        data_set_default_fields = {
            "id",
            "measuring_instrument",
            "data_start",
            "data_end",
            "data_is_speed_measured",
            "data_count",
            "data_is_stale",
            "uuid",
        }
        if instrument is not None:
            data_set_default_fields.add("measuring_instrument_serial")
        self.assertEqual(
            set(resp_data_set), data_set_default_fields | data_set_extra_fields
        )
        self.assertEqual(resp_data_set["id"], measurement.data_set.id)
        self.assertEqual(
            resp_data_set["measuring_instrument"],
            (
                None
                if instrument is None
                else wsgi_request.build_absolute_uri(
                    reverse(
                        "v1:measuring:measuring-instrument-detail",
                        kwargs={"serial": instrument.serial},
                    )
                )
            ),
        )
        if instrument is not None:
            self.assertEqual(
                resp_data_set["measuring_instrument_serial"], instrument.serial
            )
        self.assertEqual(
            resp_data_set["data_start"],
            (
                None
                if measurement.data_start is None
                else measurement.data_set.data_start.isoformat().replace("+00:00", "Z")
            ),
        )
        self.assertEqual(
            resp_data_set["data_end"],
            (
                None
                if measurement.data_start is None
                else measurement.data_set.data_end.isoformat().replace("+00:00", "Z")
            ),
        )
        self.assertEqual(
            resp_data_set["data_is_speed_measured"],
            measurement.data_set.data_is_speed_measured,
        )
        self.assertEqual(resp_data_set["data_count"], measurement.data_set.data_count)


class ArgosMeasurementDataSetsAPITestsResponseFieldsMixin(object):
    assertEqual: typing.Callable

    def _test_argos_data_set_response_fields(
        self, response_data, wsgi_request, *, data_set, extra_fields=None
    ):
        if extra_fields is None:
            extra_fields = set()

        self.assertEqual(response_data["directions"], data_set.directions)
        self.assertEqual(response_data["directions_valid"], data_set.directions_valid)
        self.assertEqual(response_data["port_lines"], data_set.port_lines)
        self.assertEqual(response_data["distances"], data_set.distances)
        self.assertEqual(
            response_data["snapshot"],
            {
                "url": None,
                "width": None,
                "height": None,
            },
        )
        if "upload" in extra_fields:
            self._test_argos_upload_response_fields(
                response_data["upload"], wsgi_request, upload=data_set.upload
            )

    def _test_argos_upload_response_fields(
        self, response_data, wsgi_request, *, upload
    ):
        self.assertEqual(response_data["zip_password"], upload.zip_password)
        self.assertEqual(response_data["id"], upload.id)
        self.assertEqual(
            response_data["measuring_instrument"],
            wsgi_request.build_absolute_uri(
                reverse(
                    "v1:measuring:measuring-instrument-detail",
                    kwargs={"serial": upload.measuring_instrument},
                )
            ),
        )
        self.assertEqual(
            response_data["measurement_time"],
            upload.measurement_time.isoformat().replace("+00:00", "Z"),
        )


class ArgosMeasurementsAPITestsResponseFieldsMixin(
    MeasurementsAPITestsResponseFieldsMixin,
    ArgosMeasurementDataSetsAPITestsResponseFieldsMixin,
):
    def _test_argos_response_fields(
        self,
        response_data,
        wsgi_request,
        extra_fields=None,
        data_set_extra_fields=None,
        *args,
        **kwargs,
    ):
        if extra_fields is None:
            extra_fields = set()
        if data_set_extra_fields is None:
            data_set_extra_fields = set()

        self._test_response_fields(
            response_data,
            wsgi_request,
            *args,
            **kwargs,
            extra_fields=extra_fields
            | {
                "directions",
                "directions_valid",
                "data_sources",
                "directions_pedestrians_cls",
                "direction_names_pedestrians_cls",
                "can_be_deleted",
                "pedestrians_polygons_neighbor_map",
            },
            data_set_extra_fields=data_set_extra_fields
            | {
                "directions",
                "directions_valid",
                "port_lines",
                "distances",
                "snapshot",
                "instrument_operation_mode",
                "country",
                "polygon_mode",
                "polygons",
                "directions_pedestrians_cls",
                "is_endless",
                "is_streamed",
                "can_be_recounted",
            },
        )
        measurement = kwargs["measurement"]
        self.assertEqual(response_data["directions"], measurement.directions)
        self.assertEqual(
            response_data["directions_pedestrians_cls"],
            measurement.directions_pedestrians_cls,
        )
        self.assertEqual(
            response_data["direction_names_pedestrians_cls"],
            measurement.direction_names_pedestrians_cls,
        )
        self.assertEqual(
            response_data["directions_valid"], measurement.directions_valid
        )
        self.assertEqual(
            response_data["directions_valid"], measurement.directions_valid
        )
        self.assertEqual(response_data["data_sources"], measurement.data_sources)
        if "data_sets" in extra_fields:
            for _, response_data_data_set in enumerate(response_data["data_sets"]):
                self._test_argos_data_set_response_fields(
                    response_data_data_set,
                    wsgi_request,
                    data_set=measurement.argos_data_sets.get(
                        id=response_data_data_set["id"]
                    ),
                    extra_fields=data_set_extra_fields,
                )


class MeasurementsAPITests(ArgosMeasurementsAPITestsResponseFieldsMixin, APITestCase):
    """
    Test suite for `measuring.Measurement` API endpoints
    """

    client_class = MeasuringAPIClient
    maxDiff = None

    def test_list_measurement_num_queries(self):
        """
        Test that joining (pre-fetching) works when listing multiple measurements
        with nested data sets
        """
        user = CustomerUserFactory()
        ArgosMeasurementFactory.create_batch(
            size=2,
            creator=user,
            data_set__measuring_instrument=MeasuringInstrumentFactory(
                owner=user.organization, instrument_type="argos"
            ),
        )
        self.client.force_authenticate(user)
        with self.assertNumQueries(4):
            self.client.get_measurements()

    def test_measurement_list_pagination(self):
        """
        Test that pagination works correctly when listing measurements.
        """
        superuser = DistributorUserFactory(is_superuser=True)
        ArgosMeasurementFactory.create_batch(size=18)
        self.client.force_authenticate(superuser)

        response = self.client.get_measurements(limit=10)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data["results"]), 10)

        response_next_page = self.client.get_measurements(limit=10, offset=10)
        self.assertEqual(
            response_next_page.status_code,
            status.HTTP_200_OK,
            response_next_page.data,
        )
        self.assertEqual(len(response_next_page.data["results"]), 8)

    def test_measurement_list_pagination_ordering(self):
        """
        Test that ordering works correctly when listing measurements.
        """
        superuser = DistributorUserFactory(is_superuser=True)
        ArgosMeasurementFactory.create_batch(size=20, data_set=True)
        self.client.force_authenticate(superuser)
        response = self.client.get_measurements(limit=10, offset=10)
        response_ids = [measurement["id"] for measurement in response.data["results"]]
        expected_order = list(
            Measurement.objects.annotate(data_start=Min("data_sets__data_start"))
            .filter(id__in=response_ids)
            .order_by("-data_start")
            .values_list("id", flat=True)
        )
        self.assertEqual(response_ids, expected_order)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data["results"]), 10)

    def test_measurement_list_can_be_sorted_on_measurement_time(self):
        """
        Test that pagination and sorting works correctly on measurement time.
        """
        superuser = DistributorUserFactory(is_superuser=True)
        ArgosMeasurementFactory.create_batch(size=5, data_set=True)
        self.client.force_authenticate(superuser)

        first_measurement = (
            Measurement.objects.annotate(data_start=Min("data_sets__data_start"))
            .order_by("data_start")
            .first()
        )
        last_measurement = (
            Measurement.objects.annotate(data_start=Min("data_sets__data_start"))
            .order_by("-data_start")
            .first()
        )

        # Call measurements in different ways and make sure it all works as expected
        response = self.client.get_measurements(ordering="dataStart")
        self.assertEqual(response.data["results"][0]["id"], first_measurement.id)

        response = self.client.get_measurements(ordering="-dataStart")
        self.assertEqual(response.data["results"][0]["id"], last_measurement.id)

    def test_measurement_list_can_be_sorted_on_site_name(self):
        """
        Test that pagination and sorting works correctly on location.
        """
        superuser = DistributorUserFactory(is_superuser=True)
        ArgosMeasurementFactory.create_batch(size=5)
        self.client.force_authenticate(superuser)

        first_measurement = Measurement.objects.order_by("measuring_site__name").first()
        last_measurement = Measurement.objects.order_by("-measuring_site__name").first()

        response = self.client.get_measurements(ordering="measuring_site__name")
        self.assertEqual(response.data["results"][0]["id"], first_measurement.id)

        response = self.client.get_measurements(ordering="measuringSite.name")
        self.assertEqual(response.data["results"][0]["id"], first_measurement.id)

        response = self.client.get_measurements(ordering="measuringSite__name")
        self.assertEqual(response.data["results"][0]["id"], first_measurement.id)

        response = self.client.get_measurements(ordering="measuring_site.name")
        self.assertEqual(response.data["results"][0]["id"], first_measurement.id)

        response = self.client.get_measurements(ordering="-measuring_site__name")
        self.assertEqual(response.data["results"][0]["id"], last_measurement.id)

        response = self.client.get_measurements(ordering="-measuringSite.name")
        self.assertEqual(response.data["results"][0]["id"], last_measurement.id)

        response = self.client.get_measurements(ordering="-measuringSite__name")
        self.assertEqual(response.data["results"][0]["id"], last_measurement.id)

        response = self.client.get_measurements(ordering="-measuring_site.name")
        self.assertEqual(response.data["results"][0]["id"], last_measurement.id)

    def test_superuser_can_list_measurement_filters_measurements_on_organization(
        self,
    ):
        """
        Test measurements list gets filtered by organization Id on superuser requests
        """
        user1 = DistributorUserFactory(is_superuser=True)
        user2 = DistributorUserFactory()
        ArgosMeasurementFactory.create_batch(size=2, creator=user1)
        ArgosMeasurementFactory.create_batch(size=5, creator=user2)

        self.client.force_authenticate(user1)
        response = self.client.get_measurements(owner=user2.organization_id)
        self.assertEqual(response.data["count"], 5)

        self.client.force_authenticate(user2)
        response = self.client.get_measurements(owner=user1.organization_id)
        self.assertEqual(response.data["count"], 0)

    def test_superuser_can_list_measurement_filters_measurements_on_meaurement_time(
        self,
    ):
        """
        Test measurements list gets filtered by meaurement_time on superuser requests
        """
        user = DistributorUserFactory(is_superuser=True)
        data_start1 = datetime.datetime(2020, 5, 20, 19, 10, tzinfo=pytz.UTC)
        data_start2 = datetime.datetime(2020, 9, 20, 22, 12, tzinfo=pytz.UTC)
        ArgosMeasurementFactory(creator=user, data_set__data_start=data_start1)
        ArgosMeasurementFactory(creator=user, data_set__data_start=data_start2)

        self.client.force_authenticate(user)
        response = self.client.get_measurements(
            date_after=datetime.datetime(2020, 5, 20, 00, 00, tzinfo=pytz.UTC),
            date_before=datetime.datetime(2020, 5, 21, 00, 00, tzinfo=pytz.UTC),
        )
        self.assertEqual(response.data["count"], 1)

    def test_list_measurement_returns_all_organization_measurements_if_id_none(
        self,
    ):
        """
        Test all measurements list returns when filter is none and caller is superuser
        """
        user1 = DistributorUserFactory(is_superuser=True)
        user2 = DistributorUserFactory()
        ArgosMeasurementFactory.create_batch(size=2, creator=user1)
        ArgosMeasurementFactory.create_batch(size=5, creator=user2)
        self.client.force_authenticate(user1)
        response = self.client.get_measurements()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["count"], 7)

    def test_can_list_only_own_measurements_if_caller_is_not_superuser(self):
        """
        Test that a non superuser can query only his own measurement instances
        """
        user = CustomerUserFactory()
        ArgosMeasurementFactory.create_batch(size=2)
        ArgosMeasurementFactory(creator=user)
        self.client.force_authenticate(user)
        response = self.client.get_measurements()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["count"], 1)

    def test_can_list_all_measurements_if_caller_is_superuser(self):
        """
        Test that a super user can query all measurement instances
        """
        superuser = DistributorUserFactory(is_superuser=True)
        ArgosMeasurementFactory.create_batch(size=2)
        self.client.force_authenticate(superuser)
        response = self.client.get_measurements()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["count"], 2)

    def test_list_measurements_response_fields(self):
        """
        Test that fields in response for listing measurements
        """
        user: User = CustomerUserFactory()
        measurement: ArgosMeasurement = ArgosMeasurementFactory(
            creator=user, data_set=True
        )
        self.client.force_authenticate(user)
        response = self.client.get_measurements()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["count"], 1)
        self._test_response_fields(
            response.data["results"][0],
            response.wsgi_request,
            measurement=measurement,
            user=user,
        )

    def test_can_get_own_measurement_if_caller_is_not_superuser(self):
        """
        Test that a non super user can query one of his own measurement instances
        """
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(creator=user)
        self.client.force_authenticate(user)
        response = self.client.get_argos_measurement(measurement.id)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_can_not_get_foreign_measurement_if_caller_is_not_superuser(self):
        """
        Test that a non super user can not query one of a foreign owner's
        measurement instances
        """
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory()
        self.client.force_authenticate(user)
        response = self.client.get_argos_measurement(measurement.id)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    def test_can_get_foreign_measurement_if_caller_is_superuser(self):
        """
        Test that a super user can query any measurement instance
        """
        superuser = DistributorUserFactory(is_superuser=True)
        measurement = ArgosMeasurementFactory()
        self.client.force_authenticate(superuser)
        response = self.client.get_argos_measurement(measurement.id)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_get_measurement_response_fields(self):
        """
        Test that fields in response for getting a measurement
        """
        user = CustomerUserFactory()
        instrument = MeasuringInstrumentFactory(owner=user.organization)
        measurement = ArgosMeasurementFactory(
            creator=user,
            data_set__measuring_instrument=instrument,
            data_set__data_source_type=ArgosMeasurementUpload.DATA_SOURCE_TYPE,
            upload__zip_password="test",
        )
        self.client.force_authenticate(user)
        response = self.client.get_argos_measurement(measurement.id)
        self._test_argos_response_fields(
            response.data,
            response.wsgi_request,
            measurement=measurement,
            user=user,
            instrument=instrument,
            extra_fields={"data_sets", "update_data_task_id"},
        )
        self.assertEqual(None, response.data["update_data_task_id"])

    def test_get_measurement_response_fields_if_is_superuser(self):
        """
        Test that fields in response for getting a measurement if user is superuser
        """
        superuser = DistributorUserFactory(is_superuser=True)
        instrument = MeasuringInstrumentFactory(owner=superuser.organization)
        measurement = ArgosMeasurementFactory(
            creator=superuser,
            data_set__measuring_instrument=instrument,
            data_set__data_source_type=ArgosMeasurementUpload.DATA_SOURCE_TYPE,
            upload__zip_password="19",
        )

        self.client.force_authenticate(superuser)
        response = self.client.get_argos_measurement(measurement.id)
        self._test_argos_response_fields(
            response.data,
            response.wsgi_request,
            measurement=measurement,
            user=superuser,
            instrument=instrument,
            extra_fields={"data_sets", "update_data_task_id"},
            data_set_extra_fields={"upload"},
        )
        self.assertEqual(None, response.data["update_data_task_id"])

    def test_can_only_change_certain_fields(self):
        """
        Test that a user can only change certain fields
        """
        user = CustomerUserFactory()
        directions = [
            MeasuringObjectMultiDirection.N,
            MeasuringObjectMultiDirection.W,
            MeasuringObjectMultiDirection.E,
            MeasuringObjectMultiDirection.S,
        ]
        direction_names = {
            MeasuringObjectMultiDirection.N: "North",
            MeasuringObjectMultiDirection.W: "West",
            MeasuringObjectMultiDirection.E: "East",
            MeasuringObjectMultiDirection.S: "South",
        }
        coordinates = Point(9.12345, 50.12345)
        measuring_site = MeasuringSiteFactory(creator=user)
        measuring_instrument = MeasuringInstrumentFactory(owner=user.organization)
        data_start = datetime.datetime(2020, 5, 20, 19, 10, tzinfo=pytz.UTC)
        data_end = datetime.datetime(2020, 5, 20, 22, 12, tzinfo=pytz.UTC)
        data_count = 100
        is_speed_measured = True
        measurement = ArgosMeasurementFactory(
            creator=user,
            direction_names=direction_names,
            coordinates=coordinates,
            measuring_site=measuring_site,
            data_set__measuring_instrument=measuring_instrument,
            data_set__directions=directions,
            data_set__data_start=data_start,
            data_set__data_end=data_end,
            data_set__data_count=data_count,
            data_set__data_is_speed_measured=is_speed_measured,
        )
        new_measuring_site = MeasuringSiteFactory(creator=user)
        new_direction_names = {
            MeasuringObjectMultiDirection.N: "North",
            MeasuringObjectMultiDirection.W: "West",
            MeasuringObjectMultiDirection.E: "East",
            MeasuringObjectMultiDirection.S: "South",
        }
        new_coordinates = Point(9.993682, 53.551085)
        self.client.force_authenticate(user)
        response = self.client.change_argos_measurement(
            measurement.pk,
            instrument_type="sdr",
            coordinates={
                "longitude": new_coordinates.x,
                "latitude": new_coordinates.y,
            },
            direction_names=new_direction_names,
            measuring_site=reverse(
                "v1:measuring:measuring-site-detail",
                kwargs={"pk": new_measuring_site.pk},
            ),
            measuring_instrument=reverse(
                "v1:measuring:measuring-instrument-detail",
                kwargs={"serial": MeasuringInstrumentFactory().serial},
            ),
            owner=reverse(
                "v1:organizations:distributor-detail",
                kwargs={"pk": CustomerFactory()},
            ),
            data_start=datetime.datetime(2020, 6, 12, 12, 4, tzinfo=pytz.UTC),
            data_end=datetime.datetime(2020, 6, 12, 14, 34, tzinfo=pytz.UTC),
            data_count=25,
            data_is_speed_measured=False,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

        measurement.refresh_from_db()
        self.assertEqual(measurement.instrument_type, "argos")
        self.assertEqual(measurement.coordinates.x, new_coordinates.x)
        self.assertEqual(measurement.coordinates.y, new_coordinates.y)
        self.assertEqual(measurement.direction_names, new_direction_names)
        self.assertEqual(measurement.measuring_site, new_measuring_site)
        self.assertEqual(
            measurement.data_set.measuring_instrument, measuring_instrument
        )
        self.assertEqual(measurement.owner, user.organization)
        self.assertEqual(measurement.data_start, data_start)
        self.assertEqual(measurement.data_end, data_end)
        self.assertEqual(measurement.data_count, data_count)
        self.assertEqual(measurement.data_is_speed_measured, is_speed_measured)

    def test_can_change_measurement_measuring_site_by_id(self):
        """
        Test that a user can change the measuring site of a measurement by using
        the measuring site id (instead of the URL)
        """
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(creator=user)
        new_site = MeasuringSiteFactory(creator=user)
        self.client.force_authenticate(user)
        response = self.client.change_argos_measurement(
            measurement.pk,
            measuring_site_id=new_site.pk,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            Measurement.objects.filter(
                id=measurement.pk,
                measuring_site=new_site,
            ).exists()
        )

    def test_can_change_measurement_owner_if_caller_is_superuser(self):
        """
        Test that a superuser can change the owner of a measurement by
        using the owner URL
        """
        user = DistributorUserFactory(is_superuser=True)
        measurement = ArgosMeasurementFactory(creator=user)
        new_owner = CustomerUserFactory()
        self.client.force_authenticate(user)
        response = self.client.change_argos_measurement(
            measurement.pk,
            owner=reverse(
                "v1:organizations:customer-detail",
                kwargs={"pk": new_owner.organization.pk},
            ),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        measurement.refresh_from_db()
        self.assertEqual(measurement.owner, new_owner.organization)

    def test_can_not_change_measurement_owner_if_caller_is_not_superuser(self):
        """
        Test that a non-superuser cannot change the owner of a measurement
        """
        user = DistributorUserFactory(is_superuser=False)
        measurement = ArgosMeasurementFactory(creator=user)
        new_owner = CustomerUserFactory()
        self.client.force_authenticate(user)
        self.client.change_argos_measurement(
            measurement.pk,
            owner=reverse(
                "v1:organizations:customer-detail",
                kwargs={"pk": new_owner.organization.pk},
            ),
        )
        measurement.refresh_from_db()
        self.assertEqual(measurement.owner, user.organization)

    def test_can_not_duplicate_measurement_if_caller_is_not_superuser(self):
        """
        Test that a non super user can not duplicate measurement instance
        """
        user = CustomerUserFactory()
        foreign_measurement = ArgosMeasurementFactory()
        self.client.force_authenticate(user)
        response = self.client.duplicate_measurement(
            foreign_measurement.pk,
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_can_duplicate_measurement_if_caller_is_superuser(self):
        """
        Test that a non super user can duplicate measurement instance
        """
        user = DistributorUserFactory(is_superuser=True)
        foreign_measurement = ArgosMeasurementFactory()
        self.client.force_authenticate(user)
        response = self.client.duplicate_measurement(
            foreign_measurement.pk,
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("owner", response.data)
        self.assertIn("message", response.data["owner"][0])
        self.assertEqual(
            response.data["owner"][0]["message"], "This field is required."
        )
        self.assertEqual(response.data["owner"][0]["code"], "required")

    def test_can_not_change_foreign_measurement_if_caller_is_not_superuser(
        self,
    ):
        """
        Test that a non super user can not change a foreign measuring instance
        """
        user = CustomerUserFactory()
        new_site = MeasuringSiteFactory(creator=user)
        self.client.force_authenticate(user)
        response = self.client.change_argos_measurement(
            ArgosMeasurementFactory().pk,
            measuring_site=reverse(
                "v1:measuring:measuring-site-detail", kwargs={"pk": new_site.pk}
            ),
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    def test_user_can_not_change_measurement_to_foreign_measuring_site(
        self,
    ):
        """
        Test that a non super user can not change the measuring site of a measuring
        instance to an instance he does not own
        """
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(creator=user)
        self.client.force_authenticate(user)
        response = self.client.change_argos_measurement(
            measurement.pk,
            measuring_site=reverse(
                "v1:measuring:measuring-site-detail",
                kwargs={"pk": MeasuringSiteFactory().pk},
            ),
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertIn("measuring_site", response.data)
        self.assertEqual(response.data["measuring_site"][0]["code"], "does_not_exist")

    def test_can_change_foreign_measurement_if_caller_is_superuser(self):
        """
        Test that a super user can change a foreign measuring instance
        """
        superuser = DistributorUserFactory(is_superuser=True)
        measurement = ArgosMeasurementFactory(creator=superuser)
        new_foreign_site = MeasuringSiteFactory()
        self.client.force_authenticate(superuser)
        response = self.client.change_argos_measurement(
            measurement.pk,
            measuring_site=reverse(
                "v1:measuring:measuring-site-detail",
                kwargs={"pk": new_foreign_site.pk},
            ),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            ArgosMeasurement.objects.filter(
                id=measurement.pk,
                measuring_site=new_foreign_site,
            ).exists()
        )

    def test_change_measurement_response_fields(self):
        """
        Test that change measurement response includes all fields.
        """
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(creator=user, data_set=True)
        measuring_site = MeasuringSiteFactory(creator=user)
        self.client.force_authenticate(user)
        response = self.client.change_argos_measurement(
            measurement.pk,
            measuring_site=reverse(
                "v1:measuring:measuring-site-detail",
                kwargs={"pk": measuring_site.pk},
            ),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        measurement.refresh_from_db()
        self._test_argos_response_fields(
            response.data,
            response.wsgi_request,
            measurement=measurement,
            user=user,
            extra_fields={"data_sets", "update_data_task_id"},
        )
        self.assertEqual(None, response.data["update_data_task_id"])

    def test_measurement_is_accepted_on_change(self):
        """
        Test that the measurement is automatically accepted as soon as it is
        changed (for the first time)
        """
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(creator=user)
        self.client.force_authenticate(user)
        response = self.client.change_argos_measurement(
            measurement.pk,
            measuring_site=reverse(
                "v1:measuring:measuring-site-detail",
                kwargs={"pk": MeasuringSiteFactory(creator=user).pk},
            ),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            ArgosMeasurement.objects.filter(
                id=measurement.pk, is_accepted=True
            ).exists()
        )

    @mock.patch("measuring.views.delete_measurement.delay")
    def test_can_delete_measurement_if_caller_is_owner(self, mock_delete_measurement):
        """
        Test that a user can delete his measurement instance
        """
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(creator=user)
        self.assertFalse(measurement.is_being_deleted)
        self.client.force_authenticate(user)
        response = self.client.delete_argos_measurement(
            measurement.pk,
        )
        self.assertEqual(
            response.status_code, status.HTTP_204_NO_CONTENT, response.data
        )
        self.assertTrue(mock_delete_measurement.called)
        # User access to measurement is revoked immediately
        response = self.client.get_argos_measurement(measurement.id)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    def test_can_not_delete_foreign_measurement_if_caller_is_not_superuser(
        self,
    ):
        """
        Test that a non super user can not delete a foreign measurement instance
        """
        user = CustomerUserFactory()
        foreign_measurement = ArgosMeasurementFactory()
        self.client.force_authenticate(user)
        response = self.client.delete_argos_measurement(
            foreign_measurement.pk,
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    @mock.patch("measuring.views.delete_measurement.delay")
    def test_can_delete_foreign_measurement_if_caller_is_superuser(
        self, mock_delete_measurement
    ):
        """
        Test that a super user can delete a foreign measurement instance
        """
        superuser = DistributorUserFactory(is_superuser=True)
        foreign_measurement = ArgosMeasurementFactory()
        self.client.force_authenticate(superuser)
        response = self.client.delete_argos_measurement(
            foreign_measurement.pk,
        )
        self.assertEqual(
            response.status_code, status.HTTP_204_NO_CONTENT, response.data
        )
        self.assertTrue(mock_delete_measurement.called)
        # User access to measurement is revoked immediately
        response = self.client.get_argos_measurement(foreign_measurement.id)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    @mock.patch(
        "django.utils.timezone.now",
        mock.Mock(return_value=datetime.datetime(2021, 4, 1, tzinfo=pytz.UTC)),
    )
    @mock.patch("time.time", mock.MagicMock(return_value=1630670052))
    def test_can_export_csv(self):
        """
        Test that a user can export a csv file
        """
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(
            creator=user, data_set__data_start=timezone.now()
        )
        self.client.force_authenticate(user)
        response = self.client.download_measurement_csv_export(pk=measurement.id)
        self.assertEqual(status.HTTP_200_OK, response.status_code)
        expected_file_url = (
            f"/media/measurements/{measurement.uuid}"
            f"/exports/csv/1630670052/{measurement.measuring_site}_20210401.csv"
        )
        self.assertEqual(
            response.wsgi_request.build_absolute_uri(expected_file_url),
            response.data["file_url"],
        )

    @mock.patch(
        "django.utils.timezone.now",
        mock.Mock(return_value=datetime.datetime(2021, 4, 1, tzinfo=pytz.UTC)),
    )
    @mock.patch("time.time", mock.MagicMock(return_value=1630670052))
    def test_can_export_excel_csv(self):
        """
        Test that a user can export an excel csv file
        """
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(
            creator=user, data_set__data_start=timezone.now()
        )
        self.client.force_authenticate(user)
        response = self.client.download_measurement_excel_csv_export(pk=measurement.id)
        self.assertEqual(status.HTTP_200_OK, response.status_code)
        expected_file_url = (
            f"/media/measurements/{measurement.uuid}"
            f"/exports/csv/1630670052/{measurement.measuring_site}_20210401.csv"
        )
        self.assertEqual(
            response.wsgi_request.build_absolute_uri(expected_file_url),
            response.data["file_url"],
        )

    @mock.patch(
        "django.utils.timezone.now",
        mock.Mock(return_value=datetime.datetime(2021, 4, 1, tzinfo=pytz.UTC)),
    )
    @mock.patch("time.time", mock.MagicMock(return_value=1630670052))
    def test_can_export_lisa_csv(self):
        """
        Test that a user can export a LISA+ csv file
        """
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(
            creator=user, data_set__data_start=timezone.now()
        )
        self.client.force_authenticate(user)
        response = self.client.download_measurement_lisa_csv_export(pk=measurement.id)
        self.assertEqual(status.HTTP_200_OK, response.status_code)
        expected_file_url = (
            f"/media/measurements/{measurement.uuid}"
            f"/exports/csv/1630670052/{measurement.measuring_site}_20210401.exp"
        )
        self.assertEqual(
            response.wsgi_request.build_absolute_uri(expected_file_url),
            response.data["file_url"],
        )

    def _test_report_measurement(self, report_type, excluded_fields=None):
        """
        Function for testing report functionality depending on provided type
        """
        if excluded_fields is None:
            excluded_fields = []

        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(creator=user)
        self.client.force_authenticate(user)
        with mock.patch.object(
            Measurement,
            "{}_report".format(report_type),
            autospec=True,
            return_value=None,
        ):
            response = self.client.report_argos_measurement(
                report_type,
                measurement.pk,
            )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        new_obj_qs = measurement.reports.filter(
            creator=user, owner=user.organization, measurement=measurement
        )
        self.assertTrue(new_obj_qs.exists(), msg=measurement.reports.values().get())
        report_obj = new_obj_qs[0]

        exp_resp_data = {
            "id": report_obj.id,
            "url": response.wsgi_request.build_absolute_uri(
                reverse(
                    "v1:reporting:{}-report-detail".format(report_type),
                    kwargs={"pk": report_obj.pk},
                )
            ),
            "creator": response.wsgi_request.build_absolute_uri(
                reverse("v1:accounts:user-detail", kwargs={"pk": user.pk})
            ),
            "owner": response.wsgi_request.build_absolute_uri(
                reverse(
                    "v1:organizations:customer-detail",
                    kwargs={"pk": user.organization.pk},
                )
            ),
            "created_at": report_obj.created_at.isoformat().replace("+00:00", "Z"),
            "report_file": response.wsgi_request.build_absolute_uri(
                report_obj.report_file.url
            ),
            "config_timezone": "UTC",
            "config_start_date": None,
            "config_end_date": None,
            "config_start_time": None,
            "config_end_time": None,
            "config_time_interval": None,
            "config_weekdays": None,
            "config_vehicle_classes": None,
            "site_name": "",
            # 'site_description': '',
            "site_direction_names": None,
            "author_institution": "",
            # 'author_department': '',
            "author_street": "",
            "author_postal_code": "",
            "author_city": "",
            # 'author_contact': '',
            "author_country": "",
            "author_phone": "",
            "author_email": "",
            "author_logo": None,
        }

        for excluded_field in excluded_fields:
            del exp_resp_data[excluded_field]

        self.assertDictEqual(response.data, exp_resp_data)

    def test_pdf_report_measurement(self):
        """
        Test that change measurement response includes all fields.
        """
        self._test_report_measurement("pdf")

    def test_xls_report_measurement(self):
        """
        Test that change measurement response includes all fields.
        """
        self._test_report_measurement("xls")

    @mock.patch("measuring.tasks.delete_measurement.delay")
    def test_deletion_is_being_executed_in_background(self, mocked_delete_measurement):
        """
        Test that a user can delete his measurement instance
        and it is being executed in the background
        """
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(creator=user)
        self.assertFalse(measurement.is_being_deleted)
        self.client.force_authenticate(user)
        response = self.client.delete_argos_measurement(
            measurement.pk,
        )
        self.assertEqual(
            response.status_code, status.HTTP_204_NO_CONTENT, response.data
        )
        measurement.refresh_from_db()
        self.assertTrue(measurement.is_being_deleted)
        self.assertTrue(Measurement.objects.filter(id=measurement.pk).exists())
        self.assertTrue(mocked_delete_measurement.called)


# noinspection PyArgumentList
class ArgosMeasurementsAPITests(
    ArgosMeasurementsAPITestsResponseFieldsMixin, APITestCase
):
    client_class = MeasuringAPIClient

    def test_list_argos_measurement_num_queries(self):
        """
        Test that joining (pre-fetching) when listing multiple measurements with
        nested data sets
        """
        user = CustomerUserFactory()
        ArgosMeasurementFactory.create_batch(
            size=2,
            creator=user,
            data_set__measuring_instrument=MeasuringInstrumentFactory(
                owner=user.organization, instrument_type="argos"
            ),
        )
        self.client.force_authenticate(user)
        with self.assertNumQueries(3):
            self.client.get_argos_measurements()

    def test_list_argos_measurements_response_fields(self):
        """
        Test that fields in response for listing measurements
        """
        user = CustomerUserFactory()
        instrument = MeasuringInstrumentFactory(
            instrument_type="argos", owner=user.organization
        )
        measurement = ArgosMeasurementFactory(
            creator=user,
            data_set__measuring_instrument=instrument,
            data_set__directions=list(MeasuringObjectMultiDirection),
        )

        self.client.force_authenticate(user)
        response = self.client.get_argos_measurements()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data), 1)
        self._test_argos_response_fields(
            response.data[0],
            response.wsgi_request,
            measurement=measurement,
            user=user,
            instrument=instrument,
        )

    def test_can_create_argos_measurement_with_random_data_if_caller_is_superuser(
        self,
    ):
        """
        Test that a super user can create a measurement with random data
        """
        superuser = DistributorUserFactory(is_superuser=True)
        site = MeasuringSiteFactory(creator=superuser)
        instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="AG00001",
            owner=superuser.organization,
        )

        self.client.force_authenticate(superuser)

        coordinates = Point(9.993682, 53.551085)
        start = datetime.datetime(2018, 1, 1, 10, tzinfo=pytz.UTC)
        end = datetime.datetime(2018, 1, 2, 18, tzinfo=pytz.UTC)
        directions = ["N", "S", "SW", "W"]
        direction_names = {
            "N": "North",
            "S": "South",
            "W": "West",
            "SW": "South West",
        }

        response = self.client.create_argos_measurement(
            data_start=start,
            data_end=end,
            measuring_site=reverse(
                "v1:measuring:measuring-site-detail", kwargs={"pk": site.pk}
            ),
            measuring_instrument=reverse(
                "v1:measuring:measuring-instrument-detail",
                kwargs={"serial": instrument.serial},
            ),
            coordinates={
                "longitude": coordinates.x,
                "latitude": coordinates.y,
            },
            directions=directions,
            direction_names=direction_names,
            track_weights=[
                {
                    "origin": "N",
                    "dest": "N",
                    "weight": 0,
                },
                {
                    "origin": "N",
                    "dest": "S",
                    "weight": 10,
                },
                {
                    "origin": "N",
                    "dest": "W",
                    "weight": 10,
                },
                {
                    "origin": "N",
                    "dest": "SW",
                    "weight": 10,
                },
                {
                    "origin": "S",
                    "dest": "N",
                    "weight": 5,
                },
                {
                    "origin": "S",
                    "dest": "S",
                    "weight": 0,
                },
                {
                    "origin": "S",
                    "dest": "W",
                    "weight": 5,
                },
                {
                    "origin": "S",
                    "dest": "SW",
                    "weight": 5,
                },
                {
                    "origin": "W",
                    "dest": "N",
                    "weight": 10,
                },
                {
                    "origin": "W",
                    "dest": "S",
                    "weight": 10,
                },
                {
                    "origin": "W",
                    "dest": "W",
                    "weight": 0,
                },
                {
                    "origin": "W",
                    "dest": "SW",
                    "weight": 5,
                },
                {
                    "origin": "SW",
                    "dest": "N",
                    "weight": 10,
                },
                {
                    "origin": "SW",
                    "dest": "S",
                    "weight": 10,
                },
                {
                    "origin": "SW",
                    "dest": "W",
                    "weight": 10,
                },
                {
                    "origin": "SW",
                    "dest": "SW",
                    "weight": 0,
                },
            ],
            adt=100,
            speed_mu=50,
            speed_sigma=3,
            vehicle_class_weights=[
                63,
                2,
                5,
                2,
                4,
                1,
                10,
                2,
                1,
                3,
                7,
                1,
                1,
                1,
                1,
                1,
                1,
            ],
            daily_hour_weights=[
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                3,
                5,
                5,
                10,
                15,
                20,
                25,
                12,
                5,
                0,
                0,
                0,
                0,
                0,
            ],
            time_frame={"start": datetime.time(10), "end": datetime.time(18)},
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

        measurement = ArgosMeasurement.objects.get(id=response.data["id"])

        self.assertEqual(measurement.coordinates.x, coordinates.x)
        self.assertEqual(measurement.coordinates.y, coordinates.y)
        self.assertEqual(measurement.creator, superuser)
        self.assertEqual(measurement.owner, superuser.organization)
        self.assertEqual(measurement.directions, directions)
        self.assertIsNotNone(measurement.measuring_site)
        self.assertEqual(measurement.measuring_site.coordinates.x, site.coordinates.x)
        self.assertEqual(measurement.measuring_site.coordinates.y, site.coordinates.y)
        self.assertTrue(measurement.data_is_speed_measured)
        self.assertIsNotNone(measurement.data_start)
        self.assertIsNotNone(measurement.data_end)

        self.assertTrue(measurement.data_set.data_is_speed_measured)
        self.assertIsNotNone(measurement.data_set.data_start)
        self.assertIsNotNone(measurement.data_set.data_end)
        self.assertNotEqual(measurement.data_set.data_count, 0)
        self.assertEqual(measurement.data_set.measuring_instrument, instrument)
        self.assertEqual(measurement.data_set.argos.snapshot.name, "")
        self.assertEqual(measurement.data_set.argos.snapshot_width, None)
        self.assertEqual(measurement.data_set.argos.snapshot_height, None)
        self.assertEqual(measurement.data_set.argos.port_lines, None)
        self.assertEqual(measurement.data_set.argos.distances, None)
        self.assertEqual(measurement.data_set.argos.directions, directions)

    def test_non_superuser_cannot_create_argos_measurement_with_random_data(
        self,
    ):
        """
        Test that a non super user can not create a measurement with random data
        """
        user = CustomerUserFactory()
        instrument = MeasuringInstrumentFactory(
            instrument_type="argos", serial="AG00001", owner=user.organization
        )
        self.client.force_authenticate(user)

        start = datetime.datetime(2018, 1, 1, 10, tzinfo=pytz.UTC)
        end = datetime.datetime(2018, 1, 2, 18, tzinfo=pytz.UTC)

        response = self.client.create_argos_measurement(
            start=start,
            end=end,
            coordinates={
                "longitude": 9.993682,
                "latitude": 53.551085,
            },
            measuring_instrument=reverse(
                "v1:measuring:measuring-instrument-detail",
                kwargs={"serial": instrument.serial},
            ),
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_can_change_nested_data_set_fields(self):
        """
        Test that it is possible to change fields on the related nested data sets
        """
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(creator=user, data_set=True)
        self.client.force_authenticate(user)
        response = self.client.change_argos_measurement(
            measurement.pk,
            data_sets=[
                {
                    "id": measurement.data_set.id,
                    "port_lines": PORT_LINES_EKZ_WEIDEN,
                }
            ],
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            response.data["data_sets"][0]["port_lines"], PORT_LINES_EKZ_WEIDEN
        )

        measurement.refresh_from_db()
        self.assertEqual(
            measurement.data_set.port_lines,
            [ArgosPortLine(**pl) for pl in PORT_LINES_EKZ_WEIDEN],
        )
        self.assertTrue(measurement.data_is_stale)

    def test_can_not_change_nested_data_set_fields_if_nested_id_missing(self):
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(creator=user, data_set=True)
        self.client.force_authenticate(user)
        response = self.client.change_argos_measurement(
            measurement.pk,
            data_sets=[
                {
                    "port_lines": PORT_LINES_EKZ_WEIDEN,
                    "distances": DISTANCES_EKZ_WEIDEN,
                }
            ],
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(
            response.data["data_sets"][0]["non_field_errors"][0]["code"],
            "nested_id_missing",
        )

    def test_change_nested_data_set_fields_validation(self):
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(
            creator=user,
            data_set__port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_MAUSPFAD],
        )
        self.client.force_authenticate(user)
        response = self.client.change_argos_measurement(
            measurement.pk,
            data_sets=[{"id": measurement.data_set.id, "directions": ["NW", "S", "E"]}],
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(
            response.data["data_sets"][0]["directions"][0]["code"],
            "len_port_lines_not_matched",
        )

    def test_od_matrix_response(self):
        """
        Test `od_matrix` field in response.
        """
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(creator=user, is_merge=True)
        ds_1 = measurement.create_data_set(
            port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_EKZ_WEIDEN],
            directions=[
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
            ],
            od_filters=[
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[0]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[1]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[1]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[0]).line,
                ),
            ],
        )
        ds_2 = measurement.create_data_set(
            port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_MAUSPFAD],
            directions=[
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
                MeasuringObjectMultiDirection.W,
                MeasuringObjectMultiDirection.E,
            ],
            od_filters=[
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[0]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[1]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                ),
            ],
        )
        self.client.force_authenticate(user)
        response = self.client.get_argos_measurement(measurement.id)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            response.data["od_matrix"],
            {
                "W": {"S": ds_2.id, "E": ds_2.id, "N": ds_2.id, "W": ds_2.id},
                "N": {"S": ds_1.id},
                "S": {"N": ds_1.id},
            },
        )

    def test_change_od_matrix(self):
        """
        Test changing `od_matrix` and test that `.update_from_data_source()`
        is called for each `ArgosMeasurementDataSet` instance
        """
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(
            creator=user,
            is_merge=True,
            is_merge_valid=False,
        )
        data_set_1 = measurement.create_data_set(
            port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_EKZ_WEIDEN],
            directions=[
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
            ],
            directions_valid=True,
        )
        data_set_2 = measurement.create_data_set(
            port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_MAUSPFAD],
            directions=[
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
                MeasuringObjectMultiDirection.W,
                MeasuringObjectMultiDirection.E,
            ],
            directions_valid=True,
        )
        ds_id_1 = data_set_1.id
        ds_id_2 = data_set_2.id
        self.client.force_authenticate(user)
        response = self.client.change_argos_measurement(
            measurement.id,
            od_matrix={
                "S": {"S": ds_id_1, "E": ds_id_2, "N": ds_id_1, "W": ds_id_2},
                "E": {"S": ds_id_2, "E": ds_id_2, "N": ds_id_2, "W": ds_id_2},
                "N": {"S": ds_id_1, "E": ds_id_2, "N": ds_id_1, "W": ds_id_2},
                "W": {"S": ds_id_2, "E": ds_id_2, "N": ds_id_2, "W": ds_id_2},
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        data_set_1.refresh_from_db()
        self.assertCountEqual(
            data_set_1.od_filters,
            [
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[0]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[0]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[0]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[1]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[1]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[0]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[1]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[1]).line,
                ),
            ],
        )
        data_set_2.refresh_from_db()
        self.assertCountEqual(
            data_set_2.od_filters,
            [
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[0]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[0]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[1]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[1]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[0]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[1]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[0]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[1]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                ),
            ],
        )

        measurement.refresh_from_db()
        self.assertTrue(measurement.is_merge_valid)

    def test_changing_od_matrix_invalidates_data(self):
        """Test that changing `od_matrix` invalidates data on all related
        `ArgosMeasurementDataSet` instance."""
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(
            creator=user,
            is_merge=True,
            is_merge_valid=True,
        )
        data_set_1 = measurement.create_data_set(
            port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_EKZ_WEIDEN],
            directions=[
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
            ],
            directions_valid=True,
            od_filters=[
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[0]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[0]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[0]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[1]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[1]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[0]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[1]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[1]).line,
                ),
            ],
            data_status=ArgosMeasurementDataSet.DATA_STATUS_VALID,
        )
        data_set_2 = measurement.create_data_set(
            port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_MAUSPFAD],
            directions=[
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
                MeasuringObjectMultiDirection.W,
                MeasuringObjectMultiDirection.E,
            ],
            directions_valid=True,
            od_filters=[
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[0]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[0]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[1]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[1]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[0]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[1]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[0]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[1]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                ),
            ],
            data_status=ArgosMeasurementDataSet.DATA_STATUS_VALID,
        )
        ds_id_1 = data_set_1.id
        ds_id_2 = data_set_2.id
        self.client.force_authenticate(user)
        response = self.client.change_argos_measurement(
            measurement.id,
            od_matrix={
                "S": {"S": ds_id_2, "E": ds_id_2, "N": ds_id_1, "W": ds_id_2},
                "E": {"S": ds_id_2, "E": ds_id_2, "N": ds_id_2, "W": ds_id_2},
                "N": {"S": ds_id_1, "E": ds_id_2, "N": ds_id_1, "W": ds_id_2},
                "W": {"S": ds_id_2, "E": ds_id_2, "N": ds_id_2, "W": ds_id_2},
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        data_set_1.refresh_from_db()
        self.assertEqual(data_set_1.data_status, data_set_1.DATA_STATUS_STALE)
        data_set_2.refresh_from_db()
        self.assertEqual(data_set_2.data_status, data_set_2.DATA_STATUS_STALE)

    def test_not_changing_od_matrix_does_not_invalidate_data(self):
        """
        Test that not changing `od_matrix` does not invalidate data
        on any of the `ArgosMeasurementDataSet` instances
        """
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(
            creator=user,
            is_merge=True,
            is_merge_valid=True,
        )
        data_set_1 = measurement.create_data_set(
            port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_EKZ_WEIDEN],
            directions=[
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
            ],
            directions_valid=True,
            od_filters=[
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[0]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[0]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[0]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[1]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[1]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[0]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[1]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[1]).line,
                ),
            ],
            data_status=ArgosMeasurementDataSet.DATA_STATUS_VALID,
        )
        data_set_2 = measurement.create_data_set(
            port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_MAUSPFAD],
            directions=[
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
                MeasuringObjectMultiDirection.W,
                MeasuringObjectMultiDirection.E,
            ],
            directions_valid=True,
            od_filters=[
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[0]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[0]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[1]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[1]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[0]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[1]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[0]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[1]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[2]).line,
                ),
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_MAUSPFAD[3]).line,
                ),
            ],
            data_status=ArgosMeasurementDataSet.DATA_STATUS_VALID,
        )

        # First test by not providing `od_matrix` at all
        self.client.force_authenticate(user)
        response = self.client.change_argos_measurement(
            measurement.id,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(data_set_1.data_status, data_set_1.DATA_STATUS_VALID)
        self.assertEqual(data_set_2.data_status, data_set_2.DATA_STATUS_VALID)

        # Second test by providing the already existing `od_matrix` value
        ds_id_1 = data_set_1.id
        ds_id_2 = data_set_2.id
        self.client.force_authenticate(user)
        response = self.client.change_argos_measurement(
            measurement.id,
            od_matrix={
                "S": {"S": ds_id_1, "E": ds_id_2, "N": ds_id_1, "W": ds_id_2},
                "E": {"S": ds_id_2, "E": ds_id_2, "N": ds_id_2, "W": ds_id_2},
                "N": {"S": ds_id_1, "E": ds_id_2, "N": ds_id_1, "W": ds_id_2},
                "W": {"S": ds_id_2, "E": ds_id_2, "N": ds_id_2, "W": ds_id_2},
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(data_set_1.data_status, data_set_1.DATA_STATUS_VALID)
        self.assertEqual(data_set_2.data_status, data_set_2.DATA_STATUS_VALID)

    def test_change_od_matrix_validate_not_a_dict(self):
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(creator=user, is_merge=True)
        self.client.force_authenticate(user)
        response = self.client.change_argos_measurement(
            measurement.id, od_matrix="not_a_dict"
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(response.data["od_matrix"][0]["code"], "not_a_dict")

    def test_change_od_matrix_validate_invalid_key(self):
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(creator=user, is_merge=True)
        self.client.force_authenticate(user)
        # invalid key
        response = self.client.change_argos_measurement(
            measurement.id, od_matrix={"invalid_key": {"S": 0}}
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(response.data["od_matrix"][0]["code"], "invalid_key")
        # invalid sub key
        response = self.client.change_argos_measurement(
            measurement.id, od_matrix={"S": {"invalid_key": 0}}
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(response.data["od_matrix"]["s"][0]["code"], "invalid_key")

    def test_change_od_matrix_validate_incomplete(self):
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(creator=user, is_merge=True)
        data_set_1 = measurement.create_data_set(
            port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_EKZ_WEIDEN],
            directions=[
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
            ],
            directions_valid=True,
        )
        data_set_2 = measurement.create_data_set(
            port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_MAUSPFAD],
            directions=[
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
                MeasuringObjectMultiDirection.W,
                MeasuringObjectMultiDirection.E,
            ],
            directions_valid=True,
        )
        ds_id_1 = data_set_1.id
        ds_id_2 = data_set_2.id
        self.client.force_authenticate(user)
        response = self.client.change_argos_measurement(
            measurement.id,
            od_matrix={
                "S": {"S": ds_id_1, "E": ds_id_2, "N": ds_id_1, "W": ds_id_2},
                "E": {"S": ds_id_2, "E": ds_id_2, "N": ds_id_2, "W": ds_id_2},
                "N": {"S": ds_id_1, "E": ds_id_2, "N": ds_id_1, "W": ds_id_2},
                "W": {"S": ds_id_2, "E": ds_id_2, "N": ds_id_2},
            },
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(response.data["od_matrix"][0]["code"], "incomplete")

    def test_change_od_matrix_validate_invalid_data_set_id(self):
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(creator=user, is_merge=True)
        data_set_1 = measurement.create_data_set(
            port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_EKZ_WEIDEN],
            directions=[
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
            ],
            directions_valid=True,
        )
        data_set_2 = measurement.create_data_set(
            port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_MAUSPFAD],
            directions=[
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
                MeasuringObjectMultiDirection.W,
                MeasuringObjectMultiDirection.E,
            ],
            directions_valid=True,
        )
        ds_id_1 = data_set_1.id
        ds_id_2 = data_set_2.id
        self.client.force_authenticate(user)
        response = self.client.change_argos_measurement(
            measurement.id,
            od_matrix={
                "S": {"S": ds_id_1, "E": ds_id_2, "N": ds_id_1, "W": ds_id_2},
                "E": {"S": ds_id_2, "E": ds_id_2, "N": ds_id_2, "W": ds_id_2},
                "N": {"S": ds_id_1, "E": ds_id_2, "N": ds_id_1, "W": ds_id_2},
                "W": {"S": ds_id_2, "E": ds_id_2, "N": ds_id_2, "W": 99999},
            },
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(response.data["od_matrix"][0]["code"], "invalid_data_set_id")

    def test_change_od_matrix_validate_unknown_direction(self):
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(creator=user, is_merge=True)
        data_set_1 = measurement.create_data_set(
            port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_EKZ_WEIDEN],
            directions=[
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
            ],
            directions_valid=True,
        )
        data_set_2 = measurement.create_data_set(
            port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_MAUSPFAD],
            directions=[
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
                MeasuringObjectMultiDirection.W,
                MeasuringObjectMultiDirection.E,
            ],
            directions_valid=True,
        )
        ds_id_1 = data_set_1.id
        ds_id_2 = data_set_2.id
        ds_id_1_but_should_be_ds_id_2 = ds_id_1
        self.client.force_authenticate(user)
        response = self.client.change_argos_measurement(
            measurement.id,
            od_matrix={
                "S": {
                    "S": ds_id_1,
                    "E": ds_id_1_but_should_be_ds_id_2,
                    "N": ds_id_1,
                    "W": ds_id_2,
                },
                "E": {"S": ds_id_2, "E": ds_id_2, "N": ds_id_2, "W": ds_id_2},
                "N": {"S": ds_id_1, "E": ds_id_2, "N": ds_id_1, "W": ds_id_2},
                "W": {"S": ds_id_2, "E": ds_id_2, "N": ds_id_2, "W": ds_id_2},
            },
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(response.data["od_matrix"][0]["code"], "unknown_direction")

    def test_change_od_matrix_validate_invalid_directions(self):
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(creator=user, is_merge=True)
        data_set_1 = measurement.create_data_set(
            port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_EKZ_WEIDEN],
            directions=[
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
            ],
            directions_valid=False,
        )
        data_set_2 = measurement.create_data_set(
            port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_MAUSPFAD],
            directions=[
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
                MeasuringObjectMultiDirection.W,
                MeasuringObjectMultiDirection.E,
            ],
            directions_valid=True,
        )
        ds_id_1 = data_set_1.id
        ds_id_2 = data_set_2.id
        self.client.force_authenticate(user)
        response = self.client.change_argos_measurement(
            measurement.id,
            od_matrix={
                "S": {"S": ds_id_1, "E": ds_id_2, "N": ds_id_1, "W": ds_id_2},
                "E": {"S": ds_id_2, "E": ds_id_2, "N": ds_id_2, "W": ds_id_2},
                "N": {"S": ds_id_1, "E": ds_id_2, "N": ds_id_1, "W": ds_id_2},
                "W": {"S": ds_id_2, "E": ds_id_2, "N": ds_id_2, "W": ds_id_2},
            },
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(response.data["od_matrix"][0]["code"], "invalid_directions")

    def test_can_delete_finished_or_unstreamed_measurement(self):
        """
        Test that it is possible to change fields on the related nested data sets
        """
        user = CustomerUserFactory()
        self.client.force_authenticate(user)

        measurement: ArgosMeasurement = ArgosMeasurementFactory(
            creator=user,
            data_set=True,
            data_set__is_streamed=False,
            data_set__is_endless=False,
        )
        finished_streamed_measurement: ArgosMeasurement = ArgosMeasurementFactory(
            creator=user,
            data_set=True,
            data_set__is_streamed=True,
            data_set__is_endless=False,
            data_set__data_end=timezone.now() + datetime.timedelta(days=-1, hours=-1),
        )

        response: Response = self.client.delete_argos_measurement(measurement.pk)
        self.assertEqual(response.status_code, 204)
        measurement.refresh_from_db()
        self.assertTrue(measurement.is_being_deleted)

        response: Response = self.client.delete_argos_measurement(
            finished_streamed_measurement.pk
        )
        self.assertEqual(response.status_code, 204)
        finished_streamed_measurement.refresh_from_db()
        self.assertTrue(finished_streamed_measurement.is_being_deleted)

    def test_cannot_delete_unfinished_streamed_measurement(self):
        """
        Test that it is possible to change fields on the related nested data sets
        """
        user = CustomerUserFactory()
        self.client.force_authenticate(user)

        endless_measurement: ArgosMeasurement = ArgosMeasurementFactory(
            creator=user,
            data_set=True,
            data_set__is_streamed=True,
            data_set__is_endless=True,
        )
        unfinished_streamed_measurement: ArgosMeasurement = ArgosMeasurementFactory(
            creator=user,
            data_set=True,
            data_set__is_streamed=True,
            data_set__is_endless=False,
            data_set__data_end=timezone.now() + datetime.timedelta(days=2),
        )

        response: Response = self.client.delete_argos_measurement(
            endless_measurement.pk
        )
        self.assertEqual(response.status_code, 409)
        response: Response = self.client.delete_argos_measurement(
            unfinished_streamed_measurement.pk
        )
        self.assertEqual(response.status_code, 409)


@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CELERY_TASK_EAGER_PROPAGATES=True,
    SUBPROCESS_JOB_EXECUTOR_ALWAYS_EAGER=True,
)
class ArgosMeasurementUploadAPITests(APITestCase):
    """
    Test suite for uploading *.argos files to create
    `measuring.ArgosMeasurement` instance
    """

    client_class = MeasuringAPIClient

    fpath_mauspfad_signed = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "importing/tests/mauspfad_signed.argos",
    )
    fpath_mauspfad_server_private_key = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "importing/tests/mauspfad_server.key",
    )
    fpath_mauspfad_server_public_key = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "importing/tests/mauspfad_server.pub",
    )
    fpath_mauspfad_device_public_key = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "importing/tests/mauspfad_device.pub",
    )

    fpath_mauspfad = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "importing/tests/mauspfad.argos",
    )

    fpath_lothringer = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "importing/tests/lothringerstr.argos",
    )
    fpath_aral1 = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "importing/tests/aral1.argos",
    )
    fpath_aral2 = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "importing/tests/aral2.argos",
    )
    # result file which contains end_time in header
    fpath_dvk = os.path.join(
        os.path.dirname(os.path.dirname(__file__)), "importing/tests/dvk.argos"
    )
    # tracking file with new RDP file format
    fpath_rdp = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "importing/tests/rdp_analysis_ErftalTV_42.argos",
    )

    fpath_mauspfad_motresults = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "importing/tests/mauspfad/motresults.csv",
    )
    fpath_upload_quota = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "importing/tests/analysis_TestTuernich.argos",
    )

    def setUp(self) -> None:
        self.tus_filename_mauspfad_signed = create_tusd_upload_from_file(
            self.fpath_mauspfad_signed
        )
        self.tus_filename_mauspfad = create_tusd_upload_from_file(self.fpath_mauspfad)
        self.tus_filename_lothringer = create_tusd_upload_from_file(
            self.fpath_lothringer
        )
        self.tus_filename_aral1 = create_tusd_upload_from_file(self.fpath_aral1)
        self.tus_filename_aral2 = create_tusd_upload_from_file(self.fpath_aral2)
        self.tus_filename_dvk = create_tusd_upload_from_file(self.fpath_dvk)
        self.tus_filename_rdp = create_tusd_upload_from_file(self.fpath_rdp)
        self.tus_filename_quota = create_tusd_upload_from_file(self.fpath_upload_quota)

    def tearDown(self) -> None:
        clean_tusd_file(self.tus_filename_mauspfad_signed)
        clean_tusd_file(self.tus_filename_mauspfad)
        clean_tusd_file(self.tus_filename_lothringer)
        clean_tusd_file(self.tus_filename_aral1)
        clean_tusd_file(self.tus_filename_aral2)
        clean_tusd_file(self.tus_filename_dvk)
        clean_tusd_file(self.tus_filename_rdp)
        clean_tusd_file(self.tus_filename_quota)

    def assertTaskStatusSuccess(self, task_id, measurement_id=None):
        uta = UserTaskArtifact.objects.get(status__task_id=task_id)
        self.assertEqual(
            UserTaskStatus.SUCCEEDED,
            uta.status.state,
            uta.status.artifacts.all()[0].text,
        )
        self.assertEqual(100, uta.status.total_steps)
        self.assertEqual(100, uta.status.completed_steps)
        if measurement_id:
            self.assertEqual({"measurement_id": measurement_id}, json.loads(uta.text))

    def assertTaskStatusError(self, task_id, error_code, **error_kwargs):
        uta = UserTaskArtifact.objects.get(status__task_id=task_id)
        self.assertEqual(UserTaskStatus.FAILED, uta.status.state)

        json_text = {"code": error_code}
        json_text.update(error_kwargs)

        uta_text: dict = json.loads(uta.text)
        uta_text_without_fmui = uta_text  # fmui -> failed_measurement_upload_id
        uta_text_without_fmui.pop("failed_measurement_upload_id", None)
        uta_text_without_fmui.pop("failed_measurement_upload_id__resolved", None)

        self.assertEqual(json_text, uta_text_without_fmui)
        self.assertEqual(100, uta.status.total_steps)
        self.assertEqual(0, uta.status.completed_steps)

    def test_upload_argos_measurement(self):
        """
        Test the upload of an ARGOS measurement file
        """
        user = CustomerUserFactory(organization__max_quota=100)
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            set_up_provision__server_private_key__from_path=self.fpath_mauspfad_server_private_key,
            set_up_provision__server_public_key__from_path=self.fpath_mauspfad_server_public_key,
            set_up_provision__device_public_key__from_path=self.fpath_mauspfad_device_public_key,
        )

        self.client.force_authenticate(user)

        response = self.client.upload_argos_measurement(
            site.id, self.tus_filename_mauspfad_signed
        )

        qs = ArgosMeasurement.objects.filter(measuring_site=site)
        self.assertTrue(qs.exists())
        measurement = qs[0]

        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertTaskStatusSuccess(response.data["task_id"], measurement.id)
        self.assertFalse(tusd_files_exist(self.tus_filename_mauspfad_signed))

        self.assertEqual(
            measurement.data_start,
            datetime.datetime(2019, 7, 25, 7, 52, 29, 554739, tzinfo=pytz.UTC),
        )
        self.assertEqual(
            measurement.data_end,
            datetime.datetime(2019, 7, 25, 8, 21, 38, 654739, tzinfo=pytz.UTC),
        )
        self.assertEqual(measurement.data_count, 24)
        self.assertEqual(measurement.data_set.analysis_tracks.count(), 81)
        self.assertEqual(
            measurement.directions,
            [
                MeasuringObjectMultiDirection.SE,
                MeasuringObjectMultiDirection.NE,
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.NW,
            ],
        )

    def test_upload_argos_measurement_with_exception_is_handled(self):
        """
        Test the upload of an ARGOS measurement file that raises an exception.
        """
        user = CustomerUserFactory(organization__max_quota=100)
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            set_up_provision__server_private_key__from_path=self.fpath_mauspfad_server_private_key,
            set_up_provision__server_public_key__from_path=self.fpath_mauspfad_server_public_key,
            set_up_provision__device_public_key__from_path=self.fpath_mauspfad_device_public_key,
        )

        self.client.force_authenticate(user)

        # Mock import measurement method to raises an exception during the upload
        with mock.patch(
            "measuring.models.ArgosMeasurementDataSet.objects.import_from_measurement_file",
            side_effect=RuntimeError("Exception raised"),
        ):
            with self.assertRaises(RuntimeError) as context:
                self.client.upload_argos_measurement(
                    site.id, self.tus_filename_mauspfad_signed
                )
                self.assertEqual("Exception raised", str(context.exception))

        user_task_error = json.loads(UserTaskArtifact.objects.get().text)
        self.assertEqual("Exception raised", user_task_error["message"])
        self.assertEqual("unknown", user_task_error["code"])

    def test_upload_argos_measurement_with_rdp_tracking_file(self):
        """
        Test the upload of an ARGOS measurement file with the new RDP format
        as tracking file
        """
        user = CustomerUserFactory(organization__max_quota=100)
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            set_up_provision=True,
        )

        self.client.force_authenticate(user)

        response = self.client.upload_argos_measurement(site.id, self.tus_filename_rdp)

        qs = ArgosMeasurement.objects.filter(measuring_site=site)
        self.assertTrue(qs.exists())
        measurement = qs[0]

        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertTaskStatusSuccess(response.data["task_id"], measurement.id)
        self.assertFalse(tusd_files_exist(self.tus_filename_rdp))

        self.assertTrue(
            measurement.data_set.argos.data_source.tracking_results_file.name.endswith(
                "rdp_format_tracking_log.bin"
            )
        )

        self.assertEqual(
            measurement.data_start,
            datetime.datetime(2024, 5, 21, 7, 57, 16, tzinfo=pytz.UTC),
        )
        self.assertEqual(
            measurement.data_end,
            datetime.datetime(2024, 5, 21, 7, 57, 16, tzinfo=pytz.UTC),
        )
        self.assertEqual(measurement.data_count, 239)
        self.assertEqual(measurement.data_set.analysis_tracks.count(), 554)
        self.assertEqual(
            measurement.directions,
            [
                MeasuringObjectMultiDirection.NW,
                MeasuringObjectMultiDirection.NE,
                MeasuringObjectMultiDirection.SE,
                MeasuringObjectMultiDirection.W,
            ],
        )

    def test_split_upload_argos_measurement(self):
        """
        Test the upload of an ARGOS measurement file that should be split
        """
        user = CustomerUserFactory(organization__max_quota=100)
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            set_up_provision__server_private_key__from_path=self.fpath_mauspfad_server_private_key,
            set_up_provision__server_public_key__from_path=self.fpath_mauspfad_server_public_key,
            set_up_provision__device_public_key__from_path=self.fpath_mauspfad_device_public_key,
        )

        self.client.force_authenticate(user)

        # noinspection PyArgumentList
        timelines = [
            ArgosMeasurementTimeline(
                datetime.datetime(2019, 7, 25, 7, 52, tzinfo=pytz.UTC),
                datetime.datetime(2019, 7, 25, 8, 7, tzinfo=pytz.UTC),
            ),
            ArgosMeasurementTimeline(
                datetime.datetime(2019, 7, 25, 8, 7, tzinfo=pytz.UTC),
                datetime.datetime(2019, 7, 25, 8, 22, tzinfo=pytz.UTC),
            ),
        ]

        response = self.client.split_upload_argos_measurement(
            site.id,
            self.tus_filename_mauspfad_signed,
            timelines,
        )

        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)

        qs = ArgosMeasurement.objects.filter(measuring_site=site)
        measurements = list(qs.order_by("id"))

        uts = UserTaskStatus.objects.get(task_id=response.data["task_id"])
        uts_children = uts.usertaskstatus_set.filter(artifacts__isnull=False).order_by(
            "created"
        )
        self.assertEqual(2, len(uts_children))
        for ind, child_uts in enumerate(uts_children):
            self.assertTaskStatusSuccess(
                child_uts.task_id,
                measurements[ind].id if len(measurements) > ind else None,
            )

        self.assertEqual(2, len(measurements))

        self.assertFalse(tusd_files_exist(self.tus_filename_mauspfad_signed))

        # Determine the number of lines of the split motresults files in total
        # and compare to the original motresults file to ensure we have no data
        # loss (we cannot compare the contents because the split files do have a
        # slightly different syntax, for example no whitespace after comma)
        # tracking_results_files_line_count = 0
        # for i, measurement in enumerate(measurements):
        #     with measurement.data_set.upload.tracking_results_file.open(
        #         "rb"
        #     ) as tracking_results_f:
        #         tracking_results_files_line_count += sum(
        #             1 for _ in tracking_results_f
        #         ) - int(bool(i))
        # with open(self.fpath_mauspfad_motresults, "rb") as original_motresults:
        #     self.assertEqual(
        #         sum(1 for _ in original_motresults), tracking_results_files_line_count
        #     )

        # TODO: the original file results in 24 objects!
        # Why does the splits have only 2!?!
        exp_data_counts = [1, 1]
        exp_analysis_track_counts = [40, 41]
        for (
            measurement,
            timeline,
            exp_data_count,
            exp_analysis_track_count,
        ) in itertools.zip_longest(
            measurements, timelines, exp_data_counts, exp_analysis_track_counts
        ):
            self.assertEqual(
                measurement.data_start,
                timeline.start,
            )
            self.assertEqual(
                measurement.data_end,
                timeline.end,
            )
            self.assertEqual(measurement.data_count, exp_data_count)
            self.assertEqual(
                measurement.data_set.analysis_tracks.count(),
                exp_analysis_track_count,
            )
            self.assertEqual(
                measurement.directions,
                [
                    MeasuringObjectMultiDirection.SE,
                    MeasuringObjectMultiDirection.NE,
                    MeasuringObjectMultiDirection.N,
                    MeasuringObjectMultiDirection.NW,
                ],
            )

    def test_split_upload_argos_measurement_with_rdp_tracking_file(self):
        """
        Test the upload of an ARGOS measurement file that should be split
        """
        user = CustomerUserFactory(organization__max_quota=100)
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            set_up_provision__server_private_key__from_path=self.fpath_mauspfad_server_private_key,
            set_up_provision__server_public_key__from_path=self.fpath_mauspfad_server_public_key,
            set_up_provision__device_public_key__from_path=self.fpath_mauspfad_device_public_key,
        )

        self.client.force_authenticate(user)

        timelines = [
            ArgosMeasurementTimeline(
                datetime.datetime(2024, 4, 10, 18, 0, tzinfo=pytz.UTC),
                datetime.datetime(2024, 4, 10, 18, 5, tzinfo=pytz.UTC),
            ),
            ArgosMeasurementTimeline(
                datetime.datetime(2024, 4, 10, 18, 5, tzinfo=pytz.UTC),
                datetime.datetime(2024, 4, 10, 18, 10, tzinfo=pytz.UTC),
            ),
        ]

        response = self.client.split_upload_argos_measurement(
            site.id,
            self.tus_filename_quota,
            timelines,
        )

        qs = ArgosMeasurement.objects.filter(measuring_site=site)
        self.assertEqual(2, qs.count())
        measurements = list(qs.order_by("id"))
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        # Since celery / the UserTask library does not work with a parent task id
        # when running in eager mode the ID of the last task is returned.
        # So let's check this
        uts = UserTaskStatus.objects.get(task_id=response.data["task_id"])
        uts_children = uts.usertaskstatus_set.filter(artifacts__isnull=False).order_by(
            "created"
        )
        self.assertEqual(2, len(uts_children))
        for child_uts, measurement in zip(uts_children, measurements):
            self.assertTaskStatusSuccess(child_uts.task_id, measurement.id)

        self.assertFalse(tusd_files_exist(self.tus_filename_quota))

        exp_data_counts = [69, 65]
        for measurement, timeline, exp_data_count in itertools.zip_longest(
            measurements, timelines, exp_data_counts
        ):
            self.assertEqual(
                measurement.data_start,
                timeline.start,
            )
            self.assertEqual(
                measurement.data_end,
                timeline.end,
            )
            self.assertEqual(measurement.data_count, exp_data_count)
            self.assertEqual(
                measurement.directions,
                [
                    MeasuringObjectMultiDirection.NW,
                    MeasuringObjectMultiDirection.N,
                    MeasuringObjectMultiDirection.E,
                    MeasuringObjectMultiDirection.SW,
                ],
            )

    def test_split_upload_argos_measurement_fails_on_quota_exceed(self):
        """
        Test argos measueremnt split raise error when instrument quota exceeded
        """
        user = CustomerUserFactory(
            organization__max_quota=24,
            organization__current_quota=20,
        )
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            set_up_provision__server_private_key__from_path=self.fpath_mauspfad_server_private_key,
            set_up_provision__server_public_key__from_path=self.fpath_mauspfad_server_public_key,
            set_up_provision__device_public_key__from_path=self.fpath_mauspfad_device_public_key,
        )
        self.client.force_authenticate(user)
        # noinspection PyArgumentList
        timelines = [
            ArgosMeasurementTimeline(
                datetime.datetime(2019, 7, 25, 7, 52, tzinfo=pytz.UTC),
                datetime.datetime(2019, 7, 26, 8, 7, tzinfo=pytz.UTC),
            ),
            ArgosMeasurementTimeline(
                datetime.datetime(2019, 7, 26, 8, 7, tzinfo=pytz.UTC),
                datetime.datetime(2019, 7, 27, 8, 22, tzinfo=pytz.UTC),
            ),
        ]
        response = self.client.split_upload_argos_measurement(
            site.id,
            self.tus_filename_mauspfad_signed,
            timelines,
        )
        self.assertEqual(response.data[0]["code"], "instrument_quota_exceeded")
        self.assertFalse(tusd_files_exist(self.tus_filename_mauspfad_signed))

    def test_upload_argos_measurement_does_not_start_same_upload_again_when_pending_or_in_progress(  # noqa: B950
        self,
    ):
        user = CustomerUserFactory()
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            set_up_provision__server_private_key__from_path=self.fpath_mauspfad_server_private_key,
            set_up_provision__server_public_key__from_path=self.fpath_mauspfad_server_public_key,
            set_up_provision__device_public_key__from_path=self.fpath_mauspfad_device_public_key,
        )

        self.client.force_authenticate(user)

        with mock.patch(
            "measuring.jobs.create_measurement_from_upload.apply_async"
        ) as create_measurement_from_upload_mock:
            response = self.client.upload_argos_measurement(
                site.id, self.tus_filename_mauspfad_signed
            )
        create_measurement_from_upload_mock.assert_called_once()
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        task_id = response.data["task_id"]

        with mock.patch(
            "measuring.jobs.create_measurement_from_upload.apply_async"
        ) as create_measurement_from_upload_mock:
            response = self.client.upload_argos_measurement(
                site.id, self.tus_filename_mauspfad_signed
            )
        create_measurement_from_upload_mock.assert_not_called()
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertEqual(task_id, response.data["task_id"])

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=False)
    def test_upload_argos_measurement_fails_if_signature_is_missing_and_not_allowed_to_be_missing(  # noqa: B950
        self,
    ):
        """
        Test the upload of an ARGOS measurement file
        """
        user = CustomerUserFactory()
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            set_up_provision=True,
        )
        self.client.force_authenticate(user)
        response = self.client.upload_argos_measurement(
            site.id, self.tus_filename_mauspfad
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertTaskStatusError(response.data["task_id"], "invalid_file")
        self.assertTrue(tusd_files_exist(self.tus_filename_mauspfad))

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=False)
    def test_superuser_can_upload_argos_measurement_succeeds_if_signature_is_missing(
        self,
    ):
        """
        Test the upload of an ARGOS measurement file
        """
        user = CustomerUserFactory(is_superuser=True, organization__max_quota=100)
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            set_up_provision=True,
        )
        self.client.force_authenticate(user)
        response = self.client.upload_argos_measurement(
            site.id, self.tus_filename_mauspfad
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertTaskStatusSuccess(
            response.data["task_id"],
            ArgosMeasurement.objects.get(
                data_sets__measuring_instrument__serial="42"
            ).id,
        )
        self.assertFalse(tusd_files_exist(self.tus_filename_mauspfad))

    def test_upload_argos_measurement_invalid_file(self):
        """
        Test the upload of an invalid ARGOS measurement file
        """
        user = CustomerUserFactory()
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos", serial="42", owner=user.organization
        )

        self.client.force_authenticate(user)
        f = BytesIO(b"invalid file")
        f.name = "invalid_file.zip"
        with tempfile.NamedTemporaryFile() as invalid_file:
            invalid_file.write(b"invalid file")
            invalid_file.flush()
            tus_filename_invalid_file = create_tusd_upload_from_file(invalid_file.name)

        response = self.client.upload_argos_measurement(
            site.id, tus_filename_invalid_file
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertTaskStatusError(response.data["task_id"], "invalid_file")
        self.assertTrue(tusd_files_exist(tus_filename_invalid_file))
        clean_tusd_file(tus_filename_invalid_file)

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_upload_argos_measurement_instrument_activation_missing(self):
        """
        Test the upload of an ARGOS measurement file with unknown measuring instrument
        """
        site = MeasuringSiteFactory()
        self.client.force_authenticate(site.creator)
        response = self.client.upload_argos_measurement(
            site.id, self.tus_filename_mauspfad
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertTaskStatusError(
            response.data["task_id"], "instrument_activation_missing"
        )
        self.assertTrue(tusd_files_exist(self.tus_filename_mauspfad))

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_upload_argos_measurement_instrument_not_provisioned_yet(self):
        """
        Test that the upload of an ARGOS measurement file which is not provsioned yet
        raises an exception
        """
        user = CustomerUserFactory(organization__max_quota=100)
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos", serial="42", owner=user.organization
        )

        self.client.force_authenticate(user)

        response = self.client.upload_argos_measurement(
            site.id, self.tus_filename_mauspfad
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertTaskStatusError(response.data["task_id"], "not_provisioned_yet")
        self.assertTrue(tusd_files_exist(self.tus_filename_mauspfad))

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_upload_argos_measurement_instrument_quota_exceeded(self):
        """
        Test the upload of an ARGOS measurement file with exceeded quota
        """
        user = CustomerUserFactory(
            organization__max_quota=20,
            organization__current_quota=20,
        )
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
        )

        self.client.force_authenticate(user)
        response = self.client.upload_argos_measurement(
            site.id, self.tus_filename_mauspfad
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertTaskStatusError(
            response.data["task_id"], "instrument_quota_exceeded"
        )
        self.assertTrue(tusd_files_exist(self.tus_filename_mauspfad))

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_upload_argos_measurement_instrument_quota(self):
        """
        Test the upload of an ARGOS measurement file with counting quota
        """
        user = CustomerUserFactory(
            organization__max_quota=20,
            organization__current_quota=15,
        )
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            set_up_provision=True,
        )

        self.client.force_authenticate(user)
        response = self.client.upload_argos_measurement(site.id, self.tus_filename_dvk)
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)

        self.assertTaskStatusSuccess(
            response.data["task_id"],
            ArgosMeasurement.objects.get(
                data_sets__measuring_instrument__serial="42"
            ).id,
        )
        self.assertFalse(tusd_files_exist(self.tus_filename_dvk))
        user.refresh_from_db()
        self.assertEqual(16, user.organization.current_quota)

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_upload_argos_measurement_instrument_flat_rate_expired(self):
        """
        Test the upload of an ARGOS measurement file with expired flat rate
        """
        user = CustomerUserFactory(
            organization__max_quota=0,
            organization__current_quota=0,
        )
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            flat_rate_start_date=datetime.datetime(
                2021, 1, 10, 00, 00, 00, 000000, tzinfo=get_fixed_timezone(0)
            ),
            flat_rate_end_date=datetime.datetime(
                2021, 1, 20, 00, 00, 00, 000000, tzinfo=get_fixed_timezone(0)
            ),
        )

        self.client.force_authenticate(user)
        response = self.client.upload_argos_measurement(
            site.id, self.tus_filename_mauspfad
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertTaskStatusError(
            response.data["task_id"], "instrument_flat_rate_expired"
        )
        self.assertTrue(tusd_files_exist(self.tus_filename_mauspfad))

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_upload_argos_measurement_instrument_flat_rate_not_started_yet(
        self,
    ):
        """
        Test the upload of an ARGOS measurement file with flat rate that has
        not started yet
        """
        user = CustomerUserFactory(
            organization__max_quota=0,
            organization__current_quota=0,
        )
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            flat_rate_start_date=datetime.datetime.utcnow().replace(tzinfo=pytz.utc)
            + datetime.timedelta(2),
        )

        self.client.force_authenticate(user)
        response = self.client.upload_argos_measurement(
            site.id, self.tus_filename_mauspfad
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertTaskStatusError(
            response.data["task_id"], "instrument_flat_rate_not_started_yet"
        )
        self.assertTrue(tusd_files_exist(self.tus_filename_mauspfad))

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_upload_argos_measurement_instrument_flat_rate(self):
        """
        Test the upload of an ARGOS measurement file with not expired flat rate
        """
        user = CustomerUserFactory(
            organization__max_quota=0,
            organization__current_quota=0,
        )
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            flat_rate_start_date=datetime.datetime(
                2021, 1, 10, 00, 00, 00, 000000, tzinfo=get_fixed_timezone(0)
            ),
            flat_rate_end_date=datetime.datetime.utcnow().replace(tzinfo=pytz.utc)
            + datetime.timedelta(2),
            set_up_provision=True,
        )

        self.client.force_authenticate(user)
        response = self.client.upload_argos_measurement(
            site.id, self.tus_filename_mauspfad
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertTaskStatusSuccess(
            response.data["task_id"],
            ArgosMeasurement.objects.get(
                data_sets__measuring_instrument__serial="42"
            ).id,
        )
        self.assertFalse(tusd_files_exist(self.tus_filename_mauspfad))

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_upload_argos_measurement_instrument_flat_rate_expired_but_quota_not_exceeded(  # noqa: B950
        self,
    ):
        """
        Test the upload of an ARGOS measurement file with expired flat rate
        and counting quota
        """
        user = CustomerUserFactory(
            organization__max_quota=20,
            organization__current_quota=15,
        )
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            flat_rate_start_date=datetime.datetime(
                2021, 1, 10, 00, 00, 00, 000000, tzinfo=get_fixed_timezone(0)
            ),
            flat_rate_end_date=datetime.datetime(
                2021, 1, 20, 00, 00, 00, 000000, tzinfo=get_fixed_timezone(0)
            ),
            set_up_provision=True,
        )

        self.client.force_authenticate(user)
        response = self.client.upload_argos_measurement(site.id, self.tus_filename_dvk)
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertTaskStatusSuccess(
            response.data["task_id"],
            ArgosMeasurement.objects.get(
                data_sets__measuring_instrument__serial="42"
            ).id,
        )
        self.assertFalse(tusd_files_exist(self.tus_filename_dvk))
        user.refresh_from_db()
        self.assertEqual(16, user.organization.current_quota)

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_upload_argos_measurement_instrument_flat_rate_expired_and_quota_exceeded(
        self,
    ):
        """
        Test the upload of an ARGOS measurement file with expired flat rate
        and exceeded quota
        """
        user = CustomerUserFactory(
            organization__max_quota=20,
            organization__current_quota=20,
        )
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            flat_rate_start_date=datetime.datetime(
                2021, 1, 10, 00, 00, 00, 000000, tzinfo=get_fixed_timezone(0)
            ),
            flat_rate_end_date=datetime.datetime(
                2021, 1, 20, 00, 00, 00, 000000, tzinfo=get_fixed_timezone(0)
            ),
        )

        self.client.force_authenticate(user)
        response = self.client.upload_argos_measurement(
            site.id, self.tus_filename_mauspfad
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertTaskStatusError(
            response.data["task_id"],
            "instrument_flat_rate_expired_quota_exceeded",
        )
        self.assertTrue(tusd_files_exist(self.tus_filename_mauspfad))

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_upload_argos_measurement_instrument_flat_rate_not_started_yet_and_quota_exceeded(  # noqa: B950
        self,
    ):
        """
        Test the upload of an ARGOS measurement file with flat rate not started yet
        and exceeded quota
        """
        user = CustomerUserFactory(
            organization__max_quota=20,
            organization__current_quota=20,
        )
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            flat_rate_start_date=datetime.datetime.utcnow().replace(tzinfo=pytz.utc)
            + datetime.timedelta(2),
        )

        self.client.force_authenticate(user)

        response = self.client.upload_argos_measurement(
            site.id, self.tus_filename_mauspfad
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertTaskStatusError(
            response.data["task_id"],
            "instrument_flat_rate_not_started_yet_quota_exceeded",
        )
        self.assertTrue(tusd_files_exist(self.tus_filename_mauspfad))

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_upload_argos_measurement_instrument_file_quota_exceeded_max_quota(
        self,
    ):
        """
        Test the upload of an ARGOS measurement file with file quota exceeded max quota
        """
        user = CustomerUserFactory(
            organization__max_quota=20,
            organization__current_quota=20,
        )
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
        )

        self.client.force_authenticate(user)

        response = self.client.upload_argos_measurement(
            site.id, self.tus_filename_quota
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertTaskStatusError(
            response.data["task_id"],
            "instrument_quota_exceeded",
        )
        self.assertTrue(tusd_files_exist(self.tus_filename_quota))

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_batch_upload_argos_measurement_instrument_file_quota_exceeded_max_quota(
        self,
    ):
        """
        Test the upload of an ARGOS measurement file with file quota exceeded max quota
        """
        user = CustomerUserFactory(
            is_superuser=True,
            organization__max_quota=1,
            organization__current_quota=1,
        )
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            set_up_provision=True,
        )

        self.client.force_authenticate(user)
        response = self.client.batch_upload_argos_measurement(
            site.id, [self.tus_filename_rdp, self.tus_filename_dvk]
        )

        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertTaskStatusError(
            response.data["task_ids"][0],
            "instrument_quota_exceeded",
        )

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_upload_argos_measurement_already_existing(self):
        """
        Test duplicate upload of an ARGOS measurement file
        """
        user = CustomerUserFactory(organization__max_quota=100)
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            set_up_provision=True,
        )

        self.client.force_authenticate(user)
        response = self.client.upload_argos_measurement(
            site.id, self.tus_filename_mauspfad
        )

        existing_measurement_id = ArgosMeasurement.objects.get().id

        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertTaskStatusSuccess(response.data["task_id"], existing_measurement_id)
        self.assertFalse(tusd_files_exist(self.tus_filename_mauspfad))

        self.tus_filename_mauspfad = create_tusd_upload_from_file(self.fpath_mauspfad)
        response = self.client.upload_argos_measurement(
            site.id, self.tus_filename_mauspfad
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertTaskStatusError(
            response.data["task_id"],
            "upload_already_exists",
            measurement_id=existing_measurement_id,
            measurement_type="argos",
        )
        self.assertFalse(tusd_files_exist(self.tus_filename_mauspfad))

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_batch_upload_argos_measurement(self):
        user = CustomerUserFactory(is_superuser=True, organization__max_quota=100)
        site = MeasuringSiteFactory(creator=user)
        instrument_mauspfad = MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            set_up_provision=True,
        )
        instrument_lothringer = MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="AG0000002",
            owner=user.organization,
            set_up_provision=True,
        )

        self.client.force_authenticate(user)
        response = self.client.batch_upload_argos_measurement(
            site.id, [self.tus_filename_mauspfad, self.tus_filename_lothringer]
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)

        measurement_mauspfad = ArgosMeasurement.objects.get(
            data_sets__measuring_instrument__serial="42"
        )
        measurement_lothringer = ArgosMeasurement.objects.get(
            data_sets__measuring_instrument__serial="AG0000002"
        )
        measurements = [measurement_mauspfad, measurement_lothringer]

        for task_id, measurement in zip(response.data["task_ids"], measurements):
            self.assertTaskStatusSuccess(task_id, measurement.id)
        self.assertFalse(tusd_files_exist(self.tus_filename_mauspfad))
        self.assertFalse(tusd_files_exist(self.tus_filename_lothringer))

        self.assertEqual(
            measurement_mauspfad.data_start,
            datetime.datetime(2020, 5, 13, 19, 40, tzinfo=pytz.UTC),
        )
        # end date should be equal to `end_time` field
        # from importing/tests/mauspfad.argos which is not
        # available end time will be the time of the last object
        self.assertEqual(
            measurement_mauspfad.data_end,
            datetime.datetime(2020, 5, 13, 20, 9, 9, 100000, tzinfo=pytz.UTC),
        )
        self.assertEqual(measurement_mauspfad.data_count, 24)
        self.assertEqual(
            measurement_mauspfad.data_set.measuring_instrument,
            instrument_mauspfad,
        )

        # start date should be equal to `time` field from
        # importing/tests/lothringerstr.argos
        self.assertEqual(
            measurement_lothringer.data_start,
            datetime.datetime(2020, 5, 29, 7, 25, tzinfo=pytz.UTC),
        )
        # end date should be equal to `end_time` field
        # from importing/tests/lothringerstr.argos which is not available
        # end time will be the time of the last object
        self.assertEqual(
            measurement_lothringer.data_end,
            datetime.datetime(2020, 5, 29, 7, 26, 42, 505000, tzinfo=pytz.UTC),
        )
        self.assertEqual(measurement_lothringer.data_count, 12)
        self.assertEqual(
            measurement_lothringer.data_set.measuring_instrument,
            instrument_lothringer,
        )

    def test_batch_upload_argos_measurement_does_not_start_same_uploads_again_when_pending_or_in_progress(  # noqa: B950
        self,
    ):
        user = CustomerUserFactory(is_superuser=True)
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            set_up_provision=True,
        )
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="AG0000002",
            owner=user.organization,
            set_up_provision=True,
        )

        self.client.force_authenticate(user)

        with mock.patch(
            "measuring.jobs.create_measurement_from_upload.apply_async"
        ) as create_measurement_from_upload_mock:
            response = self.client.batch_upload_argos_measurement(
                site.id,
                [self.tus_filename_mauspfad, self.tus_filename_lothringer],
            )

            self.assertEqual(2, create_measurement_from_upload_mock.call_count)
            self.assertEqual(
                response.status_code, status.HTTP_202_ACCEPTED, response.data
            )
            self.assertEqual(2, len(response.data["task_ids"]))
            task_ids = response.data["task_ids"]

            response = self.client.batch_upload_argos_measurement(
                site.id,
                [
                    self.tus_filename_mauspfad,
                    self.tus_filename_lothringer,
                    self.tus_filename_aral1,
                ],
            )
        self.assertEqual(3, create_measurement_from_upload_mock.call_count)
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertEqual(3, len(response.data["task_ids"]))
        self.assertTrue(set(task_ids) <= set(response.data["task_ids"]))

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_merge_upload_argos_measurement(self):
        user = CustomerUserFactory(organization__max_quota=100)
        site = MeasuringSiteFactory(creator=user)
        instrument_aral1 = MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            set_up_provision=True,
        )
        instrument_aral2 = MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="43",
            owner=user.organization,
            set_up_provision=True,
        )

        self.client.force_authenticate(user)
        # TODO: Billing is apparently failing for this test because none of
        # the datasets have a valid data_end
        response = self.client.merge_upload_argos_measurement(
            site.id,
            argos_tusd_file=self.tus_filename_aral1,
            merge_with_argos_tusd_file=self.tus_filename_aral2,
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)

        measurement = ArgosMeasurement.objects.get()

        self.assertTaskStatusSuccess(response.data["task_id"], measurement.id)
        self.assertFalse(tusd_files_exist(self.tus_filename_aral1))
        self.assertFalse(tusd_files_exist(self.tus_filename_aral2))

        data_sets_qs = measurement.argos_data_sets.all()
        self.assertEqual(data_sets_qs.count(), 2)
        data_sets = list(data_sets_qs)
        # start_time of the first data_set should be equal to `time`
        # header in importing/tests/aral1.argos
        start = datetime.datetime(2020, 5, 13, 10, 45, tzinfo=pytz.UTC)
        self.assertEqual(data_sets[0].data_start, start)
        self.assertEqual(data_sets[0].data_end, None)
        self.assertEqual(data_sets[0].data_count, 0)
        self.assertEqual(data_sets[0].analysis_tracks.count(), 36)
        # start_time of the first data_set should be equal to `time`
        # header in importing/tests/aral2.argos
        self.assertEqual(data_sets[1].data_start, start)
        self.assertEqual(data_sets[1].data_end, None)
        self.assertEqual(data_sets[1].data_count, 0)
        self.assertEqual(data_sets[1].analysis_tracks.count(), 36)
        self.assertEqual(
            {instrument_aral1, instrument_aral2},
            {
                data_sets[0].measuring_instrument,
                data_sets[1].measuring_instrument,
            },
        )
        self.assertEqual(measurement.directions, [])

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_split_merge_upload_argos_measurement(self):
        user = CustomerUserFactory(organization__max_quota=100)
        site = MeasuringSiteFactory(creator=user)
        instrument_aral1 = MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            set_up_provision=True,
        )
        instrument_aral2 = MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="43",
            owner=user.organization,
            set_up_provision=True,
        )

        self.client.force_authenticate(user)

        # noinspection PyArgumentList
        timelines = [
            ArgosMeasurementTimeline(
                datetime.datetime(2020, 5, 13, 10, 45, tzinfo=pytz.UTC),
                datetime.datetime(2020, 5, 13, 10, 45, 30, tzinfo=pytz.UTC),
            ),
            ArgosMeasurementTimeline(
                datetime.datetime(2020, 5, 13, 10, 45, 30, tzinfo=pytz.UTC),
                datetime.datetime(2020, 5, 13, 10, 46, tzinfo=pytz.UTC),
            ),
        ]

        response = self.client.split_upload_argos_measurement(
            site.id,
            self.tus_filename_aral1,
            timelines,
            merge_with_argos_tusd_file=self.tus_filename_aral2,
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)

        qs = ArgosMeasurement.objects.filter(measuring_site=site)
        self.assertEqual(2, qs.count())
        measurements = list(qs.order_by("id"))

        uts = UserTaskStatus.objects.get(task_id=response.data["task_id"])
        uts_children = uts.usertaskstatus_set.filter(artifacts__isnull=False).order_by(
            "created"
        )
        self.assertEqual(2, len(uts_children))
        for child_uts, measurement in zip(uts_children, measurements):
            self.assertTaskStatusSuccess(child_uts.task_id, measurement.id)

        self.assertFalse(tusd_files_exist(self.tus_filename_aral1))
        self.assertFalse(tusd_files_exist(self.tus_filename_aral2))

        for (
            measurement,
            timeline,
        ) in itertools.zip_longest(measurements, timelines):
            data_sets_qs = measurement.argos_data_sets.all()
            self.assertEqual(data_sets_qs.count(), 2)
            data_sets = list(data_sets_qs)
            self.assertEqual(data_sets[0].data_start, timeline.start)
            self.assertEqual(data_sets[0].data_end, timeline.end)
            self.assertEqual(data_sets[0].data_count, 0)
            # start_time of the first data_set should be equal to `time`
            # header in importing/tests/aral2.argos
            self.assertEqual(data_sets[1].data_start, timeline.start)
            self.assertEqual(data_sets[1].data_end, timeline.end)
            self.assertEqual(data_sets[1].data_count, 0)
            self.assertEqual(
                {instrument_aral1, instrument_aral2},
                {
                    data_sets[0].measuring_instrument,
                    data_sets[1].measuring_instrument,
                },
            )
            self.assertEqual(measurement.directions, [])

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_split_merge_upload_argos_measurement_fails(self):
        """
        Test argos measueremnt split raise error when instrument quota
        exceeded for any instrument
        """
        user = CustomerUserFactory(
            organization__max_quota=24,
            organization__current_quota=20,
        )
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            postpaid_enabled=True,
            set_up_provision=True,
        )
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="43",
            owner=user.organization,
            set_up_provision=True,
        )
        self.client.force_authenticate(user)
        # noinspection PyArgumentList
        timelines = [
            ArgosMeasurementTimeline(
                datetime.datetime(2019, 7, 25, 7, 52, tzinfo=pytz.UTC),
                datetime.datetime(2019, 7, 26, 8, 7, tzinfo=pytz.UTC),
            ),
            ArgosMeasurementTimeline(
                datetime.datetime(2019, 7, 26, 8, 7, tzinfo=pytz.UTC),
                datetime.datetime(2019, 7, 27, 8, 22, tzinfo=pytz.UTC),
            ),
        ]

        response = self.client.split_upload_argos_measurement(
            site.id,
            self.tus_filename_aral1,
            timelines,
            merge_with_argos_tusd_file=self.tus_filename_aral2,
        )
        self.assertEqual(response.data[0]["code"], "instrument_quota_exceeded")
        self.assertFalse(tusd_files_exist(self.tus_filename_aral2))

    def test_merge_upload_argos_measurement_does_not_start_same_upload_again_when_pending_or_in_progress(  # noqa: B950
        self,
    ):
        user = CustomerUserFactory()
        site = MeasuringSiteFactory(creator=user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            set_up_provision=True,
        )
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="43",
            owner=user.organization,
            set_up_provision=True,
        )

        self.client.force_authenticate(user)

        with mock.patch(
            "measuring.tasks.create_and_merge_measurement_from_uploads.apply_async",
        ) as create_and_merge_measurement_from_uploads_mock:
            response = self.client.merge_upload_argos_measurement(
                site.id,
                argos_tusd_file=self.tus_filename_aral1,
                merge_with_argos_tusd_file=self.tus_filename_aral2,
            )
        create_and_merge_measurement_from_uploads_mock.assert_called_once()
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        task_id = response.data["task_id"]

        with mock.patch(
            "measuring.tasks.create_and_merge_measurement_from_uploads.apply_async",
        ) as create_and_merge_measurement_from_uploads_mock:
            response = self.client.merge_upload_argos_measurement(
                site.id,
                argos_tusd_file=self.tus_filename_aral1,
                merge_with_argos_tusd_file=self.tus_filename_aral2,
            )
        create_and_merge_measurement_from_uploads_mock.assert_not_called()
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertEqual(task_id, response.data["task_id"])

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_merge_upload_argos_measurement_unique_measuring_instrument(self):
        """
        Test that it is not possible to merge measurements with the same measuring
        instrument. This might be s.th. that could change in the future but for
        now we only allow mergingfiles from different measuring instruments
        (who coincide in time).
        """
        user = CustomerUserFactory(organization__max_quota=100)
        site = MeasuringSiteFactory(creator=user)
        self.client.force_authenticate(user)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            set_up_provision=True,
        )
        response = self.client.merge_upload_argos_measurement(
            site.id,
            argos_tusd_file=self.tus_filename_aral1,
            merge_with_argos_tusd_file=self.tus_filename_mauspfad,
            # both files have the instrument "42"
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)

        self.assertTaskStatusError(
            response.data["task_id"],
            "instrument_exists",
        )
        self.assertTrue(tusd_files_exist(self.tus_filename_aral1))
        self.assertTrue(tusd_files_exist(self.tus_filename_mauspfad))

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_merge_upload_argos_measurement_periods_not_match(self):
        """Test that merging two measurements fails if their periods do not match."""
        user = CustomerUserFactory(organization__max_quota=100)
        site = MeasuringSiteFactory(creator=user)
        self.client.force_authenticate(user)
        MeasuringInstrumentFactory(  # aral2
            instrument_type="argos",
            serial="43",
            owner=user.organization,
            set_up_provision=True,
        )
        MeasuringInstrumentFactory(  # mauspfad
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            set_up_provision=True,
        )

        response = self.client.merge_upload_argos_measurement(
            site.id,
            argos_tusd_file=self.tus_filename_aral2,
            merge_with_argos_tusd_file=self.tus_filename_mauspfad,
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)

        self.assertTaskStatusError(
            response.data["task_id"],
            "periods_not_match",
        )
        self.assertTrue(tusd_files_exist(self.tus_filename_aral1))
        self.assertTrue(tusd_files_exist(self.tus_filename_mauspfad))

    def test_upload_argos_measurement_tus_hook_pre_create(self):
        """
        Test the upload of an ARGOS measurement file via TuS hook and device
        authentication is working
        """
        user = CustomerUserFactory(organization__max_quota=100)
        (
            server_private_key,
            server_public_key,
        ) = generate_private_public_key_pair_encoded()
        (
            device_private_key,
            device_public_key,
        ) = generate_private_public_key_pair_encoded()
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            set_up_provision__server_private_key=server_private_key,
            set_up_provision__server_public_key=server_public_key,
            set_up_provision__device_public_key=device_public_key,
        )

        response = self.client.upload_argos_measurement_tus_hook_pre_create(
            "42",
            device_private_key,
            {
                "upload": {
                    "id": "8ed941a113a0226c655ea22ed8f07a48",
                    "size": 19683237,
                    "size_is_deferred": False,
                    "offset": 19683237,
                    "meta_data": {},
                    "is_partial": False,
                    "is_final": False,
                    "partial_uploads": None,
                    "storage": {
                        "path": "/srv/tusd-data/data/8ed941a113a0226c655ea22ed8f07a48",
                        "type": "filestore",
                    },
                },
            },
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_upload_argos_measurement_tus_hook_post_finish(self):
        """
        Test the upload of an ARGOS measurement file via TuS hook and device
        authentication is working
        """
        user = CustomerUserFactory(organization__max_quota=100)
        MeasuringInstrumentFactory(
            instrument_type="argos",
            serial="42",
            owner=user.organization,
            set_up_provision__server_private_key__from_path=self.fpath_mauspfad_server_private_key,
            set_up_provision__server_public_key__from_path=self.fpath_mauspfad_server_public_key,
            set_up_provision__device_public_key__from_path=self.fpath_mauspfad_device_public_key,
        )

        tusd_file_id = "8ed941a113a0226c655ea22ed8f07a48"
        tusd_file_info = {
            "ID": tusd_file_id,
            "Size": 0,
            "SizeIsDeferred": False,
            "Offset": 0,
            "MetaData": {},
            "IsPartial": False,
            "IsFinal": False,
            "PartialUploads": None,
            "Storage": {
                "Path": f"/srv/tusd-data/data/{tusd_file_id}",
                "Type": "filestore",
            },
        }
        with open_tusd_file(tusd_file_id, "wb") as f:
            f.write(b"bump")
        with open_tusd_file(f"{tusd_file_id}.info", "w") as info_file:
            info_file.write(json.dumps(tusd_file_info))

        with mock.patch(
            "measuring.jobs.create_measurement_from_upload.apply_async"
        ) as create_measurement_from_upload_mock:
            response = self.client.upload_argos_measurement_tus_hook_post_finish(
                "42",
                {
                    "upload": camel_to_snake(tusd_file_info),
                },
            )

        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        create_measurement_from_upload_mock.assert_called_once()


# noinspection PyArgumentList
@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CELERY_TASK_EAGER_PROPAGATES=True,
    SUBPROCESS_JOB_EXECUTOR_ALWAYS_EAGER=True,
)
class ArgosMeasurementUpdateDataAPITests(APITestCase):
    """
    Test suite for ARGOS measurement update-data endpoint
    """

    client_class = MeasuringAPIClient

    @mock.patch(
        "measuring.models.ArgosMeasurementDataSet.update_from_data_source",
        autospec=True,
    )
    def test_argos_measurement_update_data(self, update_from_data_source_mock):
        user = CustomerUserFactory()
        measurement = self._create_measurement(user)
        self.client.force_authenticate(user)
        response = self.client.update_argos_measurement_data(
            measurement.id,
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertIn("task_id", response.data)
        self.assertTrue(validate_uuid(response.data["task_id"]))
        self.assertEqual(update_from_data_source_mock.call_count, 2)

    @override_settings(RECOUNTING_FILES_RETENTION_DAYS=90, RECOUNTING_COOLDOWN_DAYS=30)
    @mock.patch(
        "measuring.models.ArgosMeasurementDataSet.update_from_data_source",
        autospec=True,
    )
    def test_cannot_update_argos_measurement_data_if_recounting_time_has_passed(
        self, update_from_data_source_mock
    ):
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(
            creator=user,
            data_set=True,
            data_set__data_source_type=ArgosMeasurementUpload.DATA_SOURCE_TYPE,
            upload=True,
        )
        upload: ArgosMeasurementUpload = measurement.argos_data_sets.first().upload
        upload.uploaded_at = timezone.now() - datetime.timedelta(days=35)
        upload.save()

        self.client.force_authenticate(user)
        response = self.client.update_argos_measurement_data(
            measurement.id,
        )

        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(
            "cannot_count_expired_measurement_data",
            response.data[0]["code"],
        )
        self.assertEqual(update_from_data_source_mock.call_count, 0)

    @mock.patch(
        "measuring.models.ArgosMeasurementDataSet.update_from_data_source",
        autospec=True,
    )
    def test_argos_measurement_update_data_force_old_counting(
        self, update_from_data_source_mock
    ):
        user = CustomerUserFactory()
        measurement = self._create_measurement(user)
        self.client.force_authenticate(user)
        response = self.client.update_argos_measurement_data(
            measurement.id, force_old_counting=True
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertIn("task_id", response.data)
        self.assertTrue(validate_uuid(response.data["task_id"]))
        self.assertTrue(
            update_from_data_source_mock.call_args.kwargs.get(
                "force_old_counting", None
            )
        )

    def test_argos_measurement_update_data_does_not_run_again_when_in_process_or_pending(  # noqa: B950
        self,
    ):
        user = CustomerUserFactory()
        measurement = self._create_measurement(user)
        self.client.force_authenticate(user)

        with mock.patch("measuring.jobs.chain") as celery_chain_mock:
            celery_chain_mock.__name__ = "chain"
            response = self.client.update_argos_measurement_data(
                measurement.id,
            )
        celery_chain_mock.assert_called_once()
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        task_id = response.data["task_id"]

        with mock.patch("measuring.jobs.chain") as celery_chain_mock:
            response = self.client.update_argos_measurement_data(
                measurement.id,
            )
        celery_chain_mock.assert_not_called()
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertEqual(task_id, response.data["task_id"])

    @mock.patch(
        "measuring.models.ArgosMeasurementDataSet.update_from_data_source",
        autospec=True,
    )
    def test_argos_measurement_update_data_validate_directions(
        self, update_from_data_source_mock
    ):
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(
            creator=user, data_set__directions_valid=False
        )
        self.client.force_authenticate(user)
        response = self.client.update_argos_measurement_data(
            measurement.id,
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(response.data[0]["code"], "invalid_directions")

    @mock.patch(
        "measuring.models.ArgosMeasurementDataSet.update_from_data_source",
        autospec=True,
    )
    def test_argos_measurement_update_data_validate_merge_status(
        self, update_from_data_source_mock
    ):
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(
            creator=user, is_merge=True, is_merge_valid=False
        )
        self.client.force_authenticate(user)
        response = self.client.update_argos_measurement_data(
            measurement.id,
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(response.data[0]["code"], "invalid_merge_status")

    @mock.patch(
        "measuring.models.ArgosMeasurementDataSet.update_from_data_source",
        autospec=True,
    )
    def test_argos_measurement_track_counting_fail(self, update_from_data_source_mock):
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(creator=user, data_set=True)
        update_from_data_source_mock.side_effect = ArgosMeasurementTrackCountingFailed(
            measurement.data_set
        )
        self.client.force_authenticate(user)
        response = self.client.update_argos_measurement_data(
            measurement.id,
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertIn("task_id", response.data)

        uta = UserTaskArtifact.objects.get(status__task_id=response.data["task_id"])
        self.assertEqual(UserTaskStatus.FAILED, uta.status.state)
        json_text = {"code": "track_counting_failed"}
        self.assertEqual(json_text, json.loads(uta.text))

    def _create_measurement(self, user) -> ArgosMeasurement:
        measurement = ArgosMeasurementFactory(
            creator=user,
            is_merge=True,
            is_merge_valid=True,
        )
        measurement.create_data_set(
            port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_EKZ_WEIDEN],
            directions=[
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
            ],
            directions_valid=True,
            data_status=ArgosMeasurementDataSet.DATA_STATUS_STALE,
        )
        measurement.create_data_set(
            port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_MAUSPFAD],
            directions=[
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
                MeasuringObjectMultiDirection.W,
                MeasuringObjectMultiDirection.E,
            ],
            directions_valid=True,
            data_status=ArgosMeasurementDataSet.DATA_STATUS_STALE,
        )
        return measurement


class ArgosMeasurementDataAPITests(APITestCase):
    """
    Test suite for ARGOS measurement data endpoint

    TODO: -Hassan: This needs to be updated to incorporate pedestrian and
    bicycles data in API responses.
    """

    client_class = MeasuringAPIClient

    def setUp(self) -> None:
        call_command("load_data", "measurement.json", verbosity=0)
        self.measurement = Measurement.objects.get(id=2)
        self.user = self.measurement.creator

    def test_retrieve_argos_measurement_data(self):
        """
        Test retrieving measurement data
        """
        self.client.force_authenticate(self.user)
        response = self.client.retrieve_argos_measurement_data(self.measurement.pk)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        exp_data = {
            "total": {
                "BICYCLE": 1.0,
                "BUS": 0.0,
                "CAR": 37.0,
                "CAR_W_TRAILER": 4.0,
                "MOTORBIKE": 0.0,
                "PEDESTRIAN": 0.0,
                "TRAIN": 0.0,
                "RIDER": 0.0,
                "SEMI_TRAILER_TRUCK": 0.0,
                "TRANSPORTER_WO_WINDOW": 1.0,
                "TRANSPORTER_W_WINDOW": 0.0,
                "TRUCK": 0.0,
                "TRUCK_W_TRAILER": 0.0,
                "COMBINATION_UNIT_TRUCK": 0.0,
                "LIGHT_TRUCK": 0.0,
                "PASSENGER_CAR": 0.0,
                "SINGLE_UNIT_TRUCK": 0.0,
                "amount": 43,
                "v15": 13.23,
                "v50": 33.5,
                "v85": 66.56,
                "vavg": 43.6,
                "vmax": 99.0,
                "vmin": 0.0,
            },
            "samples": [
                (
                    pd.Timestamp("2018-09-27 16:00:00+0200", tz="Europe/Berlin"),
                    {
                        "amount": 43.0,
                        "v15": 13.23,
                        "v50": 33.5,
                        "v85": 66.56,
                        "vavg": 43.6,
                        "vmax": 99,
                        "vmin": 0,
                        "edges": {
                            MeasuringObjectMultiDirection.N: {
                                MeasuringObjectMultiDirection.S: {
                                    "amount": 24,
                                    "v15": 10.72,
                                    "v50": 25.0,
                                    "v85": 69.84,
                                    "vavg": 48.96,
                                    "vmax": 99,
                                    "vmin": 0,
                                }
                            },
                            MeasuringObjectMultiDirection.S: {
                                MeasuringObjectMultiDirection.N: {
                                    "amount": 19,
                                    "v15": 20.17,
                                    "v50": 34.25,
                                    "v85": 54.04,
                                    "vavg": 36.84,
                                    "vmax": 72,
                                    "vmin": 1,
                                }
                            },
                        },
                        MeasuringObjectVehicleClass.BICYCLE: {
                            "amount": 1,
                            "v15": 20.0,
                            "v50": 20.0,
                            "v85": 20.0,
                            "vavg": 20.0,
                            "vmax": 20,
                            "vmin": 20,
                        },
                        MeasuringObjectVehicleClass.CAR: {
                            "amount": 37,
                            "v15": 20.84,
                            "v50": 41.75,
                            "v85": 76.86,
                            "vavg": 46.38,
                            "vmax": 99,
                            "vmin": 1,
                        },
                        MeasuringObjectVehicleClass.CAR_W_TRAILER: {
                            "amount": 4,
                            "v15": 6.75,
                            "v50": 25,
                            "v85": 45.45,
                            "vavg": 26.0,
                            "vmax": 54,
                            "vmin": 0,
                        },
                        MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: {
                            "amount": 1,
                            "v15": 35.0,
                            "v50": 35,
                            "v85": 35.0,
                            "vavg": 35.0,
                            "vmax": 35,
                            "vmin": 35,
                        },
                    },
                ),
                (
                    pd.Timestamp("2018-09-27 16:15:00+0200", tz="Europe/Berlin"),
                    None,
                ),
                (
                    pd.Timestamp("2018-09-27 16:30:00+0200", tz="Europe/Berlin"),
                    None,
                ),
                (
                    pd.Timestamp("2018-09-27 16:45:00+0200", tz="Europe/Berlin"),
                    None,
                ),
                (
                    pd.Timestamp("2018-09-27 17:00:00+0200", tz="Europe/Berlin"),
                    None,
                ),
            ],
            "edges": {
                MeasuringObjectMultiDirection.N: {
                    MeasuringObjectMultiDirection.S: {
                        "BICYCLE": 1,
                        "BUS": 0,
                        "CAR": 19,
                        "CAR_W_TRAILER": 4,
                        "MOTORBIKE": 0,
                        "PEDESTRIAN": 0,
                        "TRAIN": 0,
                        "RIDER": 0,
                        "SEMI_TRAILER_TRUCK": 0,
                        "TRANSPORTER_WO_WINDOW": 0,
                        "TRANSPORTER_W_WINDOW": 0,
                        "TRUCK": 0,
                        "TRUCK_W_TRAILER": 0,
                        "COMBINATION_UNIT_TRUCK": 0,
                        "LIGHT_TRUCK": 0,
                        "PASSENGER_CAR": 0,
                        "SINGLE_UNIT_TRUCK": 0,
                        "amount": 24,
                        "v15": 10.72,
                        "v50": 25.0,
                        "v85": 69.84,
                        "vavg": 48.96,
                        "vmax": 99,
                        "vmin": 0,
                    }
                },
                MeasuringObjectMultiDirection.S: {
                    MeasuringObjectMultiDirection.N: {
                        "BICYCLE": 0,
                        "BUS": 0,
                        "CAR": 18,
                        "CAR_W_TRAILER": 0,
                        "MOTORBIKE": 0,
                        "PEDESTRIAN": 0,
                        "TRAIN": 0,
                        "RIDER": 0,
                        "SEMI_TRAILER_TRUCK": 0,
                        "TRANSPORTER_WO_WINDOW": 1,
                        "TRANSPORTER_W_WINDOW": 0,
                        "TRUCK": 0,
                        "TRUCK_W_TRAILER": 0,
                        "COMBINATION_UNIT_TRUCK": 0,
                        "LIGHT_TRUCK": 0,
                        "PASSENGER_CAR": 0,
                        "SINGLE_UNIT_TRUCK": 0,
                        "amount": 19,
                        "v15": 20.17,
                        "v50": 34.25,
                        "v85": 54.04,
                        "vavg": 36.84,
                        "vmax": 72,
                        "vmin": 1,
                    }
                },
            },
            "peak_hours": {
                DayTimes.AFTERNOON: {
                    "datetime": pd.Timestamp(
                        "2018-09-27 16:00:00+0200", tz="Europe/Berlin"
                    ),
                    "total": [43, 0.25],
                    "edges": {
                        MeasuringObjectMultiDirection.N: {
                            "total": [24, None],
                            MeasuringObjectMultiDirection.S: [24, None],
                        },
                        MeasuringObjectMultiDirection.S: {
                            "total": [19, None],
                            MeasuringObjectMultiDirection.N: [19, None],
                        },
                    },
                },
            },
        }

        self.assertDictEqual(exp_data["total"], response.data["total"])
        self.assertListEqual(exp_data["samples"], response.data["samples"])
        self.assertDictEqual(exp_data["edges"], response.data["edges"])
        self.assertDictEqual(exp_data["peak_hours"], response.data["peak_hours"])

    def test_retrieve_measurement_data_with_custom_user_defined_percentiles(
        self,
    ):
        """
        Test retrieving measurement data with some,
        in the user configuration defined, percentiles.
        """
        # Define some user defined speed percentiles in the user's Configuration
        self.user.get_configuration().percentiles = [5, 15, 50, 85, 95]
        self.user.get_configuration().save(update_fields=["percentiles"])
        self.client.force_authenticate(self.user)
        response = self.client.retrieve_argos_measurement_data(self.measurement.pk)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

        exp_data = {
            "total": {
                "BICYCLE": 1.0,
                "BUS": 0.0,
                "CAR": 37.0,
                "CAR_W_TRAILER": 4.0,
                "COMBINATION_UNIT_TRUCK": 0.0,
                "LIGHT_TRUCK": 0.0,
                "MOTORBIKE": 0.0,
                "PASSENGER_CAR": 0.0,
                "PEDESTRIAN": 0.0,
                "TRAIN": 0.0,
                "RIDER": 0.0,
                "SEMI_TRAILER_TRUCK": 0.0,
                "SINGLE_UNIT_TRUCK": 0.0,
                "TRANSPORTER_WO_WINDOW": 1.0,
                "TRANSPORTER_W_WINDOW": 0.0,
                "TRUCK": 0.0,
                "TRUCK_W_TRAILER": 0.0,
                "amount": 43.0,
                "v15": 13.23,
                "v50": 33.5,
                "v85": 66.56,
                "v5": 4.55,
                "v95": 87.67,
                "vavg": 43.6,
                "vmax": 99.0,
                "vmin": 0.0,
            },
            "samples": [
                (
                    pd.Timestamp("2018-09-27 16:00:00+0200", tz="Europe/Berlin"),
                    {
                        "amount": 43,
                        "v15": 13.23,
                        "v50": 33.5,
                        "v85": 66.56,
                        "v5": 4.55,
                        "v95": 87.67,
                        "vavg": 43.6,
                        "vmax": 99,
                        "vmin": 0,
                        "edges": {
                            MeasuringObjectMultiDirection.N: {
                                MeasuringObjectMultiDirection.S: {
                                    "amount": 24,
                                    "v15": 10.72,
                                    "v50": 25.0,
                                    "v85": 69.84,
                                    "v5": 4.03,
                                    "v95": 87.73,
                                    "vavg": 48.96,
                                    "vmax": 99,
                                    "vmin": 0,
                                }
                            },
                            MeasuringObjectMultiDirection.S: {
                                MeasuringObjectMultiDirection.N: {
                                    "amount": 19,
                                    "v15": 20.17,
                                    "v50": 34.25,
                                    "v85": 54.04,
                                    "v5": 14.81,
                                    "v95": 69.34,
                                    "vavg": 36.84,
                                    "vmax": 72,
                                    "vmin": 1,
                                }
                            },
                        },
                        MeasuringObjectVehicleClass.BICYCLE: {
                            "amount": 1,
                            "v15": 20.0,
                            "v50": 20.0,
                            "v85": 20.0,
                            "v5": 20.0,
                            "v95": 20.0,
                            "vavg": 20.0,
                            "vmax": 20,
                            "vmin": 20,
                        },
                        MeasuringObjectVehicleClass.CAR: {
                            "amount": 37,
                            "v15": 20.84,
                            "v50": 41.75,
                            "v85": 76.86,
                            "v5": 14.74,
                            "v95": 90.77,
                            "vavg": 46.38,
                            "vmax": 99,
                            "vmin": 1,
                        },
                        MeasuringObjectVehicleClass.CAR_W_TRAILER: {
                            "amount": 4,
                            "v15": 6.75,
                            "v50": 25.0,
                            "v85": 45.45,
                            "v5": 2.25,
                            "v95": 51.15,
                            "vavg": 26.0,
                            "vmax": 54,
                            "vmin": 0,
                        },
                        MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: {
                            "amount": 1,
                            "v15": 35.0,
                            "v50": 35.0,
                            "v85": 35.0,
                            "v5": 35.0,
                            "v95": 35.0,
                            "vavg": 35.0,
                            "vmax": 35,
                            "vmin": 35,
                        },
                    },
                ),
                (
                    pd.Timestamp("2018-09-27 16:15:00+0200", tz="Europe/Berlin"),
                    None,
                ),
                (
                    pd.Timestamp("2018-09-27 16:30:00+0200", tz="Europe/Berlin"),
                    None,
                ),
                (
                    pd.Timestamp("2018-09-27 16:45:00+0200", tz="Europe/Berlin"),
                    None,
                ),
                (
                    pd.Timestamp("2018-09-27 17:00:00+0200", tz="Europe/Berlin"),
                    None,
                ),
            ],
            "edges": {
                MeasuringObjectMultiDirection.N: {
                    MeasuringObjectMultiDirection.S: {
                        "BICYCLE": 1,
                        "BUS": 0,
                        "CAR": 19,
                        "CAR_W_TRAILER": 4,
                        "COMBINATION_UNIT_TRUCK": 0,
                        "LIGHT_TRUCK": 0,
                        "MOTORBIKE": 0,
                        "PASSENGER_CAR": 0,
                        "PEDESTRIAN": 0,
                        "TRAIN": 0,
                        "RIDER": 0,
                        "SEMI_TRAILER_TRUCK": 0,
                        "SINGLE_UNIT_TRUCK": 0,
                        "TRANSPORTER_WO_WINDOW": 0,
                        "TRANSPORTER_W_WINDOW": 0,
                        "TRUCK": 0,
                        "TRUCK_W_TRAILER": 0,
                        "amount": 24,
                        "v15": 10.72,
                        "v50": 25.0,
                        "v85": 69.84,
                        "v5": 4.03,
                        "v95": 87.73,
                        "vavg": 48.96,
                        "vmax": 99,
                        "vmin": 0,
                    }
                },
                MeasuringObjectMultiDirection.S: {
                    MeasuringObjectMultiDirection.N: {
                        "BICYCLE": 0,
                        "BUS": 0,
                        "CAR": 18,
                        "CAR_W_TRAILER": 0,
                        "COMBINATION_UNIT_TRUCK": 0,
                        "LIGHT_TRUCK": 0,
                        "MOTORBIKE": 0,
                        "PASSENGER_CAR": 0,
                        "PEDESTRIAN": 0,
                        "TRAIN": 0,
                        "RIDER": 0,
                        "SEMI_TRAILER_TRUCK": 0,
                        "SINGLE_UNIT_TRUCK": 0,
                        "TRANSPORTER_WO_WINDOW": 1,
                        "TRANSPORTER_W_WINDOW": 0,
                        "TRUCK": 0,
                        "TRUCK_W_TRAILER": 0,
                        "amount": 19,
                        "v15": 20.17,
                        "v50": 34.25,
                        "v85": 54.04,
                        "v5": 14.81,
                        "v95": 69.34,
                        "vavg": 36.84,
                        "vmax": 72,
                        "vmin": 1,
                    }
                },
            },
            "peak_hours": {
                DayTimes.AFTERNOON: {
                    "datetime": pd.Timestamp(
                        "2018-09-27 16:00:00+0200", tz="Europe/Berlin"
                    ),
                    "total": [43, 0.25],
                    "edges": {
                        MeasuringObjectMultiDirection.N: {
                            "total": [24, None],
                            MeasuringObjectMultiDirection.S: [24, None],
                        },
                        MeasuringObjectMultiDirection.S: {
                            "total": [19, None],
                            MeasuringObjectMultiDirection.N: [19, None],
                        },
                    },
                },
            },
        }

        self.assertDictEqual(exp_data["total"], response.data["total"])
        self.assertListEqual(exp_data["samples"], response.data["samples"])
        self.assertDictEqual(exp_data["edges"], response.data["edges"])
        self.assertDictEqual(exp_data["peak_hours"], response.data["peak_hours"])

    def test_retrieve_argos_measurement_data_with_filtered_date_range(self):
        """
        Test retrieving measurement data with filtered date range of minimum 5 minutes
        """
        self.client.force_authenticate(self.user)

        response = self.client.retrieve_argos_measurement_data(
            self.measurement.pk,
            start=datetime.datetime(2018, 9, 27, 14, 9, 59, 999999, tzinfo=pytz.UTC),
            end=datetime.datetime(2018, 9, 27, 14, 15, tzinfo=pytz.UTC),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        exp_data = {
            "total": {
                "amount": 43.0,
                "vmin": 0.0,
                "vmax": 99.0,
                "vavg": 43.6,
                "v15": 13.23,
                "v50": 33.5,
                "v85": 66.56,
                "CAR": 37.0,
                "BICYCLE": 1.0,
                "MOTORBIKE": 0.0,
                "CAR_W_TRAILER": 4.0,
                "TRANSPORTER_W_WINDOW": 0.0,
                "TRANSPORTER_WO_WINDOW": 1.0,
                "TRUCK": 0.0,
                "TRUCK_W_TRAILER": 0.0,
                "SEMI_TRAILER_TRUCK": 0.0,
                "BUS": 0.0,
                "PEDESTRIAN": 0.0,
                "TRAIN": 0.0,
                "RIDER": 0.0,
                "PASSENGER_CAR": 0.0,
                "LIGHT_TRUCK": 0.0,
                "SINGLE_UNIT_TRUCK": 0.0,
                "COMBINATION_UNIT_TRUCK": 0.0,
            },
            "samples": [
                (
                    pd.Timestamp("2018-09-27 16:00:00+0200", tz="Europe/Berlin"),
                    {
                        "amount": 43,
                        "v15": 13.23,
                        "v50": 33.5,
                        "v85": 66.56,
                        "vavg": 43.6,
                        "vmax": 99,
                        "vmin": 0,
                        "edges": {
                            MeasuringObjectMultiDirection.N: {
                                MeasuringObjectMultiDirection.S: {
                                    "amount": 24,
                                    "v15": 10.72,
                                    "v50": 25.0,
                                    "v85": 69.84,
                                    "vavg": 48.96,
                                    "vmax": 99,
                                    "vmin": 0,
                                }
                            },
                            MeasuringObjectMultiDirection.S: {
                                MeasuringObjectMultiDirection.N: {
                                    "amount": 19,
                                    "v15": 20.17,
                                    "v50": 34.25,
                                    "v85": 54.04,
                                    "vavg": 36.84,
                                    "vmax": 72,
                                    "vmin": 1,
                                }
                            },
                        },
                        MeasuringObjectVehicleClass.CAR: {
                            "amount": 37,
                            "v15": 20.84,
                            "v50": 41.75,
                            "v85": 76.86,
                            "vavg": 46.38,
                            "vmax": 99,
                            "vmin": 1,
                        },
                        MeasuringObjectVehicleClass.BICYCLE: {
                            "amount": 1,
                            "v15": 20.0,
                            "v50": 20.0,
                            "v85": 20.0,
                            "vavg": 20.0,
                            "vmax": 20,
                            "vmin": 20,
                        },
                        MeasuringObjectVehicleClass.CAR_W_TRAILER: {
                            "amount": 4,
                            "v15": 6.75,
                            "v50": 25.0,
                            "v85": 45.45,
                            "vavg": 26.0,
                            "vmax": 54,
                            "vmin": 0,
                        },
                        MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: {
                            "amount": 1,
                            "v15": 35.0,
                            "v50": 35.0,
                            "v85": 35.0,
                            "vavg": 35.0,
                            "vmax": 35,
                            "vmin": 35,
                        },
                    },
                ),
                (
                    pd.Timestamp("2018-09-27 16:15:00+0200", tz="Europe/Berlin"),
                    None,
                ),
            ],
            "edges": {
                MeasuringObjectMultiDirection.N: {
                    MeasuringObjectMultiDirection.S: {
                        "BICYCLE": 1,
                        "BUS": 0,
                        "CAR": 19,
                        "CAR_W_TRAILER": 4,
                        "COMBINATION_UNIT_TRUCK": 0,
                        "LIGHT_TRUCK": 0,
                        "MOTORBIKE": 0,
                        "PASSENGER_CAR": 0,
                        "PEDESTRIAN": 0,
                        "RIDER": 0,
                        "SEMI_TRAILER_TRUCK": 0,
                        "SINGLE_UNIT_TRUCK": 0,
                        "TRAIN": 0,
                        "TRANSPORTER_WO_WINDOW": 0,
                        "TRANSPORTER_W_WINDOW": 0,
                        "TRUCK": 0,
                        "TRUCK_W_TRAILER": 0,
                        "amount": 24,
                        "v15": 10.72,
                        "v50": 25.0,
                        "v85": 69.84,
                        "vavg": 48.96,
                        "vmax": 99,
                        "vmin": 0,
                    }
                },
                MeasuringObjectMultiDirection.S: {
                    MeasuringObjectMultiDirection.N: {
                        "BICYCLE": 0,
                        "BUS": 0,
                        "CAR": 18,
                        "CAR_W_TRAILER": 0,
                        "COMBINATION_UNIT_TRUCK": 0,
                        "LIGHT_TRUCK": 0,
                        "MOTORBIKE": 0,
                        "PASSENGER_CAR": 0,
                        "PEDESTRIAN": 0,
                        "RIDER": 0,
                        "SEMI_TRAILER_TRUCK": 0,
                        "SINGLE_UNIT_TRUCK": 0,
                        "TRAIN": 0,
                        "TRANSPORTER_WO_WINDOW": 1,
                        "TRANSPORTER_W_WINDOW": 0,
                        "TRUCK": 0,
                        "TRUCK_W_TRAILER": 0,
                        "amount": 19,
                        "v15": 20.17,
                        "v50": 34.25,
                        "v85": 54.04,
                        "vavg": 36.84,
                        "vmax": 72,
                        "vmin": 1,
                    }
                },
            },
            "peak_hours": {
                DayTimes.AFTERNOON: {
                    "datetime": pd.Timestamp(
                        "2018-09-27 16:00:00+0200", tz="Europe/Berlin"
                    ),
                    "total": [43, 0.25],
                    "edges": {
                        MeasuringObjectMultiDirection.N: {
                            "total": [24, None],
                            MeasuringObjectMultiDirection.S: [24, None],
                        },
                        MeasuringObjectMultiDirection.S: {
                            "total": [19, None],
                            MeasuringObjectMultiDirection.N: [19, None],
                        },
                    },
                },
            },
        }

        self.assertDictEqual(exp_data["total"], response.data["total"])
        self.assertListEqual(exp_data["samples"], response.data["samples"])
        self.assertDictEqual(exp_data["edges"], response.data["edges"])
        self.assertDictEqual(exp_data["peak_hours"], response.data["peak_hours"])


# noinspection PyArgumentList,PyTypeChecker
@override_settings(
    SUBPROCESS_JOB_EXECUTOR_ALWAYS_EAGER=True,
)
class ArgosMeasurementDataSetAPITests(
    ArgosMeasurementDataSetsAPITestsResponseFieldsMixin, APITestCase
):
    """
    Test suite for nested ARGOS measurement data set API endpoint
    """

    client_class = MeasuringAPIClient

    def setUp(self) -> None:
        self.user = CustomerUserFactory()
        self.client.force_authenticate(self.user)
        self.measurement: ArgosMeasurement = ArgosMeasurementFactory(
            creator=self.user,
            data_set=True,
            data_set__measurement_span=datetime.timedelta(hours=6),
            data_set__tracks_count=100,
        )
        self.speed_measurement = ArgosMeasurementFactory(
            creator=self.user,
            data_set__data_is_speed_measured=True,
            data_set__directions=[
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
            ],
            data_set__distances=[ArgosDistance(**d) for d in DISTANCES_EKZ_WEIDEN],
            data_set__snapshot_width=1920,
            data_set__snapshot_height=1080,
        )
        self.detail_url = reverse(
            "v1:measuring:argos-measurement-data-sets-detail",
            kwargs={
                "pk": self.measurement.data_set.pk,
                "measurement_pk": self.measurement.pk,
            },
        )
        self.list_url = reverse(
            "v1:measuring:argos-measurement-data-sets-list",
            kwargs={"measurement_pk": self.measurement.pk},
        )

    def test_create_is_not_allowed(self):
        """Test that POST returns a 504 response."""
        response = self.client.post(self.list_url, data={}, format="json")
        self.assertEqual(
            response.status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
            response.data,
        )

    def test_update_is_not_allowed(self):
        """Test that PUT returns a 504 response."""
        response = self.client.put(self.detail_url, data={}, format="json")
        self.assertEqual(
            response.status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
            response.data,
        )

    def test_delete_is_not_allowed(self):
        """Test that DELETE returns a 504 response."""
        response = self.client.delete(self.detail_url, format="json")
        self.assertEqual(
            response.status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
            response.data,
        )

    def test_get_data_set_response_fields(self):
        """
        Test that fields in response for getting a ARGOS data set
        """
        user = CustomerUserFactory()
        measurement = ArgosMeasurementFactory(creator=user, data_set=True)
        self.client.force_authenticate(user)
        response = self.client.get_argos_measurement_data_set(
            measurement.data_set.id, measurement.id
        )
        self._test_argos_data_set_response_fields(
            response.data, response.wsgi_request, data_set=measurement.data_set
        )

    def test_can_list_data_sets_of_own_measurement(self):
        """Test that a user can list the data sets for his own measurement."""
        response = self.client.get_argos_measurement_data_sets(self.measurement.pk)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data), 1)
        self._test_argos_data_set_response_fields(
            response.data[0],
            response.wsgi_request,
            data_set=self.measurement.data_set,
        )

    def test_can_not_list_data_sets_of_foreign_measurement(self):
        """
        Test that a user can not list the data sets for a measurement he
        does not own.
        """
        foreign_measurement = ArgosMeasurementFactory()
        response = self.client.get_argos_measurement_data_sets(foreign_measurement.pk)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    def test_can_get_data_set_of_own_measurement(self):
        """Test that a user can retrieve the data set for his own measurement."""
        response = self.client.get_argos_measurement_data_set(
            self.measurement.data_set.pk, self.measurement.pk
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self._test_argos_data_set_response_fields(
            response.data,
            response.wsgi_request,
            data_set=self.measurement.data_set,
        )

    def test_can_not_get_data_set_of_foreign_measurement(self):
        """
        Test that a user can not retrieve the data set for a measurement
        he does not own.
        """
        foreign_measurement = ArgosMeasurementFactory(data_set=True)
        response = self.client.get_argos_measurement_data_set(
            foreign_measurement.data_set.pk, foreign_measurement.pk
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    def test_can_change_data_set_of_own_measurement(self):
        """Test that a user can update the data set for his own measurement."""
        response = self.client.change_argos_measurement_data_set(
            self.measurement.data_set.pk,
            self.measurement.pk,
            directions=["NW", "S"],
            port_lines=PORT_LINES_EKZ_WEIDEN,
            distances=DISTANCES_EKZ_WEIDEN,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.measurement.refresh_from_db()
        self.assertEqual(
            self.measurement.data_set.directions,
            [MeasuringObjectMultiDirection.NW, MeasuringObjectMultiDirection.S],
        )
        self.assertEqual(
            self.measurement.data_set.port_lines,
            [ArgosPortLine(**pl) for pl in PORT_LINES_EKZ_WEIDEN],
        )
        self.assertEqual(
            self.measurement.data_set.distances,
            [ArgosDistance(**d) for d in DISTANCES_EKZ_WEIDEN],
        )

    def test_can_not_change_data_set_of_foreign_measurement(self):
        """
        Test that a user can not update the data set for a measurement he
        does not own.
        """
        foreign_measurement = ArgosMeasurementFactory(data_set=True)
        response = self.client.change_argos_measurement_data_set(
            foreign_measurement.data_set.pk,
            foreign_measurement.pk,
            directions=["NW", "S"],
            port_lines=PORT_LINES_EKZ_WEIDEN,
            distances=DISTANCES_EKZ_WEIDEN,
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    def test_can_not_change_data_set_if_update_data_is_running(self):
        with mock.patch("measuring.jobs.chain") as celery_chain_mock:
            celery_chain_mock.__name__ = "chain"
            response = self.client.update_argos_measurement_data(
                self.measurement.id,
            )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)

        response = self.client.change_argos_measurement_data_set(
            self.measurement.data_set.pk,
            self.measurement.pk,
            directions=["NW", "S"],
            port_lines=PORT_LINES_EKZ_WEIDEN,
            distances=DISTANCES_EKZ_WEIDEN,
        )
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT, response.data)
        self.assertEqual("conflict", response.data["code"])

    @override_settings(RECOUNTING_FILES_RETENTION_DAYS=90, RECOUNTING_COOLDOWN_DAYS=30)
    def test_can_not_change_data_set_if_recounting_time_has_passed(self):
        measurement: ArgosMeasurement = ArgosMeasurementFactory(
            creator=self.user,
            data_set=True,
            data_set__data_source_type=ArgosMeasurementUpload.DATA_SOURCE_TYPE,
            data_set__port_lines=[
                ArgosPortLine(**pl) for pl in PORT_LINES_UNI_MENSA_1_2_0
            ],
            upload=True,
        )
        upload = measurement.data_set.upload
        upload.uploaded_at = timezone.now() - datetime.timedelta(days=35)
        upload.save()

        updated_portlines: typing.List[dict] = [
            asdict(portline) for portline in measurement.data_set.port_lines
        ]
        updated_portlines[0]["x1"] = updated_portlines[0]["x1"] + 0.001
        response = self.client.change_argos_measurement_data_set(
            measurement.data_set.pk,
            measurement.pk,
            port_lines=updated_portlines,
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual("measurement_cannot_be_recounted", response.data[0]["code"])

    def test_change_argos_measurement_data_set_directions_unique_validation(
        self,
    ):
        """
        Test that setting duplicate values for direction property raises
        validation error
        """
        response = self.client.change_argos_measurement_data_set(
            self.measurement.data_set.pk,
            self.measurement.pk,
            directions=["NW", "S", "E", "NW"],
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(response.data["directions"][0]["code"], "unique")

    def test_change_argos_measurement_data_set_directions_match_port_lines_length_validation(  # noqa: B950
        self,
    ):
        """
        Test that not setting a direction for each port line raises validation error
        """
        response = self.client.change_argos_measurement_data_set(
            self.measurement.data_set.pk,
            self.measurement.pk,
            port_lines=PORT_LINES_MAUSPFAD,
            directions=["NW", "S", "E"],
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(
            response.data["directions"][0]["code"], "len_port_lines_not_matched"
        )

    def test_change_argos_measurement_data_set_requires_at_least_two_port_lines(
        self,
    ):
        response = self.client.change_argos_measurement_data_set(
            self.measurement.data_set.pk,
            self.measurement.pk,
            port_lines=PORT_LINES_EKZ_WEIDEN[:1],
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(response.data["port_lines"][0]["code"], "min_length")

    def test_change_argos_measurement_data_set_validate_port_lines(self):
        invalid_port_line = {
            "name": "x2 not a number",
            "x1": 3,
            "y1": 4,
            "x2": "not a number",
            "y2": 9.3,
        }
        response = self.client.change_argos_measurement_data_set(
            self.measurement.data_set.pk,
            self.measurement.pk,
            port_lines=PORT_LINES_EKZ_WEIDEN[:1] + [invalid_port_line],
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(response.data["port_lines"][1][0]["code"], "invalid")

    def test_change_argos_speed_measurement_data_set_validate_distances_not_null(
        self,
    ):
        response = self.client.change_argos_measurement_data_set(
            self.speed_measurement.data_set.pk,
            self.speed_measurement.pk,
            distances=None,
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(response.data["distances"][0]["code"], "null")

    def test_change_argos_measurement_data_set_validate_distances(self):
        invalid_distance = {
            "lines": {"x1": "not a number", "x2": 1, "y1": 2, "y2": 3},
            "from_port_line": "A",
            "to_port_line": "B",
            "distance": 3000,
        }
        response = self.client.change_argos_measurement_data_set(
            self.measurement.data_set.pk,
            self.measurement.pk,
            distances=[invalid_distance],
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(response.data["distances"][0][0]["code"], "invalid")

    def test_invalidating_argos_measurement_directions_invalidates_merge_status(
        self,
    ):
        """
        Test that when invalidating the directions on a data set instance
        (by changing the port lines) the measurement merge status is invalidated too.
        """
        self.measurement.is_merge = True
        self.measurement.is_merge_valid = True
        self.measurement.save(update_fields=["is_merge", "is_merge_valid"])
        data_set = self.measurement.data_set
        data_set.directions_on_port_lines_change = data_set.DIRECTIONS_INVALIDATE
        data_set.save(update_fields=["directions_on_port_lines_change"])

        response = self.client.change_argos_measurement_data_set(
            self.measurement.data_set.pk,
            self.measurement.pk,
            port_lines=PORT_LINES_EKZ_WEIDEN,
        )

        self.measurement.refresh_from_db()
        data_set.refresh_from_db()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertFalse(data_set.directions_valid)
        self.assertFalse(self.measurement.is_merge_valid)

    def test_argos_measurement_directions_on_port_lines_change(self):
        """Test different direction change behaviours when changing port lines"""
        data_set = self.measurement.data_set

        data_set.directions_on_port_lines_change = data_set.DIRECTIONS_DO_NOTHING
        data_set.save(update_fields=["directions_on_port_lines_change"])
        self.client.change_argos_measurement_data_set(
            self.measurement.data_set.pk,
            self.measurement.pk,
            port_lines=PORT_LINES_EKZ_WEIDEN,
        )
        data_set.refresh_from_db()
        self.assertCountEqual(
            data_set.directions,
            [
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
                MeasuringObjectMultiDirection.W,
                MeasuringObjectMultiDirection.E,
            ],
        )
        self.assertTrue(data_set.directions_valid)

        data_set.directions_on_port_lines_change = data_set.DIRECTIONS_INVALIDATE
        data_set.save(update_fields=["directions_on_port_lines_change"])
        self.client.change_argos_measurement_data_set(
            self.measurement.data_set.pk,
            self.measurement.pk,
            port_lines=PORT_LINES_MAUSPFAD,
        )
        data_set.refresh_from_db()
        self.assertEqual(
            data_set.directions,
            [
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
                MeasuringObjectMultiDirection.W,
                MeasuringObjectMultiDirection.E,
            ],
        )
        self.assertFalse(data_set.directions_valid)

        data_set.directions_on_port_lines_change = data_set.DIRECTIONS_RECALCULATE
        data_set.save(update_fields=["directions_on_port_lines_change"])
        self.client.change_argos_measurement_data_set(
            self.measurement.data_set.pk,
            self.measurement.pk,
            port_lines=PORT_LINES_EKZ_WEIDEN,
        )
        data_set.refresh_from_db()
        self.assertCountEqual(
            data_set.directions,
            [
                MeasuringObjectMultiDirection.SE,
                MeasuringObjectMultiDirection.NW,
            ],
        )
        self.assertTrue(data_set.directions_valid)

    def test_change_argos_measurement_data_set_port_lines_invalidates_data(
        self,
    ):
        data_set = self.measurement.data_set
        data_set.data_status = data_set.DATA_STATUS_VALID
        data_set.port_lines = [ArgosPortLine(**d) for d in PORT_LINES_MAUSPFAD]
        data_set.save()

        response = self.client.change_argos_measurement_data_set(
            self.measurement.data_set.pk,
            self.measurement.pk,
            port_lines=PORT_LINES_EKZ_WEIDEN,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.measurement.refresh_from_db()
        self.assertEqual(
            self.measurement.data_set.port_lines,
            [ArgosPortLine(**d) for d in PORT_LINES_EKZ_WEIDEN],
        )
        self.assertEqual(
            self.measurement.data_set.data_status,
            self.measurement.data_set.DATA_STATUS_STALE,
        )
        self.assertTrue(self.measurement.data_is_stale)

    def test_change_argos_measurement_data_set_distances_invalidates_data(self):
        """
        Test that changing the distances invalidates the data on the
        `ArgosMeasurementDataSet` instance.
        """
        data_set = self.measurement.data_set
        data_set.data_status = data_set.DATA_STATUS_VALID
        data_set.distances = [ArgosDistance(**d) for d in DISTANCES_MAUSPFAD]
        data_set.save()

        response = self.client.change_argos_measurement_data_set(
            self.measurement.data_set.pk,
            self.measurement.pk,
            distances=DISTANCES_EKZ_WEIDEN,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.measurement.refresh_from_db()
        self.assertEqual(
            self.measurement.data_set.distances,
            [ArgosDistance(**d) for d in DISTANCES_EKZ_WEIDEN],
        )
        self.assertEqual(
            self.measurement.data_set.data_status,
            self.measurement.data_set.DATA_STATUS_STALE,
        )
        self.assertTrue(self.measurement.data_is_stale)

    def test_change_argos_measurement_data_set_clear_distances_invalidates_data(
        self,
    ):
        """
        Test that clearing the distances invalidates the data on the
        `ArgosMeasurementDataSet` instance.
        """
        data_set = self.measurement.data_set
        data_set.data_status = data_set.DATA_STATUS_VALID
        data_set.distances = [ArgosDistance(**d) for d in DISTANCES_MAUSPFAD]
        data_set.save()

        response = self.client.change_argos_measurement_data_set(
            self.measurement.data_set.pk, self.measurement.pk, distances=[]
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.measurement.refresh_from_db()
        self.assertEqual(self.measurement.data_set.distances, [])
        self.assertEqual(
            self.measurement.data_set.data_status,
            self.measurement.data_set.DATA_STATUS_STALE,
        )
        self.assertTrue(self.measurement.data_is_stale)

    def test_not_changing_argos_measurement_data_set_fields_does_not_invalidate_data(
        self,
    ):
        data_set = self.measurement.data_set
        data_set.data_status = data_set.DATA_STATUS_VALID
        data_set.save(update_fields=["data_status"])

        response = self.client.change_argos_measurement_data_set(
            self.measurement.data_set.pk,
            self.measurement.pk,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertFalse(self.measurement.data_is_stale)

        # Try again when using data set with existing port lines / distances
        # and sending exactly same values again
        data_set.data_status = data_set.DATA_STATUS_VALID
        data_set.port_lines = [ArgosPortLine(**pl) for pl in PORT_LINES_EKZ_WEIDEN]
        data_set.distances = [ArgosDistance(**d) for d in DISTANCES_EKZ_WEIDEN]
        data_set.save()
        response = self.client.change_argos_measurement_data_set(
            self.measurement.data_set.pk,
            self.measurement.pk,
            port_lines=PORT_LINES_EKZ_WEIDEN,
            distances=DISTANCES_EKZ_WEIDEN,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertFalse(self.measurement.data_is_stale)

    def test_change_argos_measurement_data_distance_lines_infers_port_lines(
        self,
    ):
        response = self.client.change_argos_measurement_data_set(
            self.speed_measurement.data_set.pk,
            self.speed_measurement.pk,
            distances=DISTANCES_MAUSPFAD[:1],
            port_lines=PORT_LINES_MAUSPFAD,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            self.speed_measurement.data_set.port_lines,
            [
                ArgosPortLine(
                    x1=1.0,
                    y1=0.14275163607768332,
                    x2=0.0,
                    y2=0.7197122094691013,
                    name="A",
                    disabled=False,
                ),
                ArgosPortLine(
                    x1=1.0,
                    y1=0.2278804722024803,
                    x2=0.22915413523201064,
                    y2=1.0,
                    name="B",
                    disabled=False,
                ),
            ],
        )

    def test_infer_port_lines_endpoint(self):
        self.client.force_authenticate(self.user)
        response: Response = (
            self.client.infer_port_lines_from_distances_and_snapshot_dimensions(
                self.speed_measurement.id, data=INFER_PORT_LINES_REQUEST_DATA
            )
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data,
            {
                "port_lines": [
                    {
                        "x1": 1.0,
                        "y1": 0.14275163607768332,
                        "x2": 0.0,
                        "y2": 0.7197122094691013,
                        "name": "A",
                        "disabled": False,
                    },
                    {
                        "x1": 1.0,
                        "y1": 0.2278804722024803,
                        "x2": 0.22915413523201064,
                        "y2": 1.0,
                        "name": "B",
                        "disabled": False,
                    },
                ]
            },
        )

    def test_that_same_port_line_name_is_not_possible(self):
        port_lines_with_double_name = copy.deepcopy(PORT_LINES_EKZ_WEIDEN)
        port_lines_with_double_name[1]["name"] = port_lines_with_double_name[0]["name"]
        response = self.client.change_argos_measurement_data_set(
            self.measurement.data_set.pk,
            self.measurement.pk,
            directions=["NW", "S"],
            port_lines=port_lines_with_double_name,
        )

        expected_data = {
            "port_lines": [
                {
                    "message": ErrorDetail(
                        string="Port line name appears more than once!",
                        code="double_port_line_name",
                    ),
                    "code": "double_port_line_name",
                }
            ]
        }

        self.assertEqual(response.data, expected_data)
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )

    def test_that_same_polygon_name_is_not_possible(self):
        response = self.client.change_argos_measurement_data_set(
            self.measurement.data_set.pk,
            self.measurement.pk,
            directions=["NW", "S"],
            port_lines=PORT_LINES_EKZ_WEIDEN,
            polygons=POLYGON_NAMES_WITH_DOUBLES_TEST,
        )

        expected_data = {
            "port_lines": [
                {
                    "message": ErrorDetail(
                        string="Polygon name appears more than once!",
                        code="double_polygon_name",
                    ),
                    "code": "double_polygon_name",
                }
            ]
        }

        self.assertEqual(response.data, expected_data)
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )

    def test_can_get_analysis_tracks_for_dataset(self):
        response: Response = self.client.get_argos_measurement_data_set_analysis_tracks(
            self.measurement.data_set.pk,
            self.measurement.pk,
            vehicle_classes=MeasuringObjectVehicleClass.all_without_groups,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_can_paginate_analysis_tracks_for_dataset(self):
        response: Response = self.client.get_argos_measurement_data_set_analysis_tracks(
            self.measurement.data_set.pk,
            self.measurement.pk,
            vehicle_classes=MeasuringObjectVehicleClass.all_without_groups,
            start=self.measurement.data_set.data_start,
            end=self.measurement.data_set.data_start + datetime.timedelta(hours=3),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(len(response.data) > 0)

    def test_superuser_can_download_modified_measurement_argos(self):
        """
        Test that a superuser can download a modified argos file
        """
        fpath_configuration = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "importing/tests/argos_configuration.xml",
        )
        fpath_tracking_results_file = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "importing/tests/motresults.csv",
        )
        fpath_snapshot_file = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "importing/tests/mauspfad/snapshot.jpg",
        )

        superuser = DistributorUserFactory(is_superuser=True)
        instrument = MeasuringInstrumentFactory(owner=superuser.organization)
        with open(fpath_snapshot_file, "rb") as snapshot_f:
            measurement = ArgosMeasurementFactory(
                creator=superuser,
                data_set__measuring_instrument=instrument,
                data_set__data_source_type=ArgosMeasurementUpload.DATA_SOURCE_TYPE,
                upload__tracking_results_file__from_path=fpath_tracking_results_file,
                upload__configuration_file__from_path=fpath_configuration,
                data_set__snapshot_f=snapshot_f,
            )
        self.client.force_authenticate(superuser)
        response: StreamingHttpResponse = self.client.download_argos_file(
            measurement.data_set.id, measurement.id
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(hasattr(response, "streaming_content"))
        content_disposition = response.get("Content-Disposition")
        self.assertIsNotNone(content_disposition)
        filename = extract_filename_from_header(content_disposition)

        _content = b"".join(response.streaming_content)  # noqa TODO: validate content?

        name = measurement.measuring_site.name
        time = measurement.data_start.strftime("%Y%m%d")

        self.assertEqual(
            f"{name}_{time}.argos",
            filename,
        )


class MeasuringInstrumentArgosProvisionAPITests(APITestCase):
    """
    Test suite for ARGOS measuring instrument provision API endpoint
    """

    client_class = MeasuringAPIClient

    def setUp(self):
        self.measuring_instrument: MeasuringInstrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            set_up_provision=True,
        )
        self.encoded_device_public_key = generate_rsa_public_key_encoded()

    def test_can_not_get_measuring_instrument_provision_list(self):
        """
        Test that get on measuring instrument provisions is not allowed
        """
        superuser_distributor_dc = DistributorUserFactory(is_superuser=True)
        self.client.force_authenticate(superuser_distributor_dc)
        response = self.client.get_measuring_instrument_argos_provision(
            self.measuring_instrument.serial,
        )
        self.assertEqual(
            response.status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
            response.data,
        )

    def test_can_not_put_measuring_instrument_provision_if_not_authenticated(
        self,
    ):
        """
        Test that unauthenticated users can not put a measuring instrument
        provision instance
        """
        response = self.client.create_measuring_instrument_argos_provision(
            self.measuring_instrument.serial,
            device_public_key=self.encoded_device_public_key,
            jetpack_version="jetpack version",
            jetson_version="jetson version",
            system_user_password="system_user_password_xyz",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_can_not_put_measuring_instrument_provision_if_authenticated_wo_provision_perm(  # noqa: B950
        self,
    ):
        """
        Test that authenticated users w/o provision permissions
        can not put a measuring instrument provision instance
        """
        superuser = DistributorUserFactory(is_superuser=True)
        self.client.force_authenticate(superuser)

        response = self.client.create_measuring_instrument_argos_provision(
            self.measuring_instrument.serial,
            device_public_key=self.encoded_device_public_key,
            jetpack_version="jetpack version",
            jetson_version="jetson version",
            system_user_password="system_user_password_xyz",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    @override_settings(
        ARGOS_UI_DEFAULT_SSL_CERT={"cert": "cert", "private_key": "pkey"},
        AWS_SECRET_ARGOS_UI_SSL_CERT=None,
    )
    def test_can_put_measuring_instrument_provision(self):
        """
        Test that an authenticated user with provision permissions
        can put a measuring instrument provision instance
        """
        operation_mode = ArgosMeasuringInstrumentOperationMode.PERMANENT.value
        user = CustomerUserFactory(permissions=["can_provision_argos_instrument"])
        MeasuringInstrumentUpdateFactory.create_batch(
            size=2,
            measuring_instrument=self.measuring_instrument,
            update__version=factory.Iterator(["v1.6.8", "v1.6.9"]),
            update__instrument_type="argos",
        )
        self.client.force_authenticate(user)

        provision_kwargs = dict(
            device_public_key=self.encoded_device_public_key,
            jetpack_version="jetpack version",
            jetson_version="jetson version",
            system_user_password="system_user_password_xyz",
            operation_mode=operation_mode,
        )

        response = self.client.create_measuring_instrument_argos_provision(
            self.measuring_instrument.serial, **provision_kwargs
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        # Assure that the ArgosInstrumentStatus for the given instrument exists
        self.assertTrue(
            len(
                [
                    obj
                    for obj in ArgosInstrumentStatus.objects.filter(
                        measuring_instrument=self.measuring_instrument,
                        jetpack_version="jetpack version",
                        jetson_version="jetson version",
                        operation_mode=operation_mode,
                    )
                    if obj.system_user_password == "system_user_password_xyz"
                ]
            )
            == 1
        )
        self._assert_provision_response_data(
            response.data, self.measuring_instrument, operation_mode
        )
        self.assertFalse(self.measuring_instrument.updates.all().exists())

    def test_versions_on_measuring_instrument_provision(self):
        """
        Test that the latest versions are stored in the ArgosInstrumentStatus
        and MeasuringInstrument
        """
        operation_mode = ArgosMeasuringInstrumentOperationMode.PERMANENT.value
        user = CustomerUserFactory(permissions=["can_provision_argos_instrument"])
        self.client.force_authenticate(user)
        new_version = "v100.99.99"

        provision_kwargs = dict(
            device_public_key=self.encoded_device_public_key,
            jetpack_version="jetpack version",
            jetson_version="jetson version",
            system_user_password="system_user_password_xyz",
            operation_mode=operation_mode,
            ui_version=new_version,
            detector_version=new_version,
            tracking_version=new_version,
            counting_version=new_version,
            system_version=new_version,
        )

        response = self.client.create_measuring_instrument_argos_provision(
            self.measuring_instrument.serial, **provision_kwargs
        )
        self.measuring_instrument.refresh_from_db()

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(self.measuring_instrument.version, new_version)

        # Assure that the ArgosInstrumentStatus for the given instrument exists
        argos_status: ArgosInstrumentStatus = self.measuring_instrument.argos_status
        self.assertEqual(argos_status.ui_version, new_version)
        self.assertEqual(argos_status.detector_version, new_version)
        self.assertEqual(argos_status.tracking_version, new_version)
        self.assertEqual(argos_status.counting_version, new_version)

    def _assert_provision_response_data(
        self,
        response_data,
        measuring_instrument,
        operation_mode,
        iot_cert: IotCertificate = None,
        root_ca_map: typing.Mapping[str, str] = None,
    ):
        self.assertEqual(
            {
                "created_at",
                "serial",
                "system_version",
                "device_public_key",
                "wifi_ssid",
                "wifi_password",
                "wifi_protocol",
                "gui_username",
                "gui_password",
                "gui_customer_name",
                "gui_customer_description",
                "server_public_key",
                "super_admin_username",
                "super_admin_password",
                "system_user_password",
                "cert",
                "private_key",
                "operation_mode",
                "aws_iot_pem",
                "aws_root_certs",
                "aws_mqtt_host",
                "aws_mqtt_port",
                "aws_mqtt_topic",
                "ui_version",
                "detector_version",
                "tracking_version",
                "counting_version",
            },
            set(response_data.keys()),
        )

        # Assure that the automatically generated fields are in response
        self.assertEqual(response_data["serial"], measuring_instrument.serial)
        self.assertEqual(response_data["system_version"], measuring_instrument.version)
        self.assertEqual(
            response_data["ui_version"],
            measuring_instrument.argos_status.ui_version,
        )
        self.assertEqual(
            response_data["detector_version"],
            measuring_instrument.argos_status.detector_version,
        )
        self.assertEqual(
            response_data["tracking_version"],
            measuring_instrument.argos_status.tracking_version,
        )
        self.assertEqual(
            response_data["counting_version"],
            measuring_instrument.argos_status.counting_version,
        )
        # self.assertEqual(
        #   response_data["device_public_key"],
        #   json.dumps(self.measuring_instrument.device_public_key)
        # )
        self.assertTrue(response_data["wifi_ssid"].startswith("argos-"))
        self.assertTrue(len(response_data["wifi_password"]) == 16)
        self.assertEqual(response_data["wifi_protocol"], "wpa-psk")
        self.assertEqual(response_data["gui_username"], "argos")
        self.assertEqual(response_data["gui_password"], "datacollect")
        self.assertEqual(
            response_data["gui_customer_name"],
            "DataCollect TrafficSystems GmbH",
        )
        self.assertEqual(
            response_data["gui_customer_description"],
            "https://www.datacollect.com",
        )
        # Assure that the private key isn't in the response
        self.assertNotIn("server_private_key", response_data)
        self.assertEqual(response_data["super_admin_username"], "admin")
        self.assertTrue(len(response_data["super_admin_password"]) == 16)
        self.assertEqual("cert", response_data["cert"])
        self.assertEqual("pkey", response_data["private_key"])
        self.assertEqual(operation_mode, response_data["operation_mode"])

        if operation_mode in [
            ArgosMeasuringInstrumentOperationMode.NEAR_REAL_TIME.value,
            ArgosMeasuringInstrumentOperationMode.MOBILE_LTE_MYTD.value,
        ]:
            self.assertEqual(iot_cert.pem, response_data["aws_iot_pem"])
            self.assertEqual(root_ca_map, response_data["aws_root_certs"])
            self.assertEqual(settings.AWS_IOT_ENDPOINT, response_data["aws_mqtt_host"])
            self.assertEqual(settings.AWS_IOT_PORT, response_data["aws_mqtt_port"])
            self.assertEqual(
                settings.AWS_IOT_ARGOS_DEVICE_TOPIC.format(
                    serial=measuring_instrument.serial
                ),
                response_data["aws_mqtt_topic"],
            )
        else:
            self.assertEqual(None, response_data["aws_iot_pem"])
            self.assertEqual(None, response_data["aws_root_certs"])
            self.assertEqual(None, response_data["aws_mqtt_host"])
            self.assertEqual(None, response_data["aws_mqtt_port"])
            self.assertEqual(None, response_data["aws_mqtt_topic"])

    def test_previous_measuring_instrument_provision(self):
        """
        Test that an authenticated user with provision permissions
        can put a measuring instrument provision instance even if this already exists.
        """
        user = CustomerUserFactory(permissions=["can_provision_argos_instrument"])
        self.client.force_authenticate(user)

        response = self.client.create_measuring_instrument_argos_provision(
            self.measuring_instrument.serial,
            device_public_key=self.encoded_device_public_key,
            jetpack_version="jetpack version",
            jetson_version="jetson version",
            system_user_password="system_user_password_xyz",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        # Assure that the ArgosInstrumentStatus for the given instrument exists
        self.assertTrue(
            ArgosInstrumentStatus.objects.filter(
                measuring_instrument=self.measuring_instrument,
            ).exists()
        )
        prev_wifi_password = response.data["wifi_password"]
        prev_server_public_key = response.data["server_public_key"]
        response = self.client.create_measuring_instrument_argos_provision(
            self.measuring_instrument.serial,
            device_public_key=generate_rsa_public_key_encoded(),
            jetpack_version="jetpack version two",
            jetson_version="jetson version two",
            system_user_password="system_user_password_xyz",
        )
        next_wifi_password = response.data["wifi_password"]
        next_server_public_key = response.data["server_public_key"]
        # Assure that the again created ArgosInstrumentStatus for the given instrument
        # does contain another data compared to the previous version.
        # (Based on random strings)
        self.assertNotEqual(prev_wifi_password, next_wifi_password)
        self.assertNotEqual(prev_server_public_key, next_server_public_key)

    def test_cant_provision_with_bad_operation_mode_choice(self):
        operation_mode = "bad_choice"
        user = CustomerUserFactory(permissions=["can_provision_argos_instrument"])
        self.client.force_authenticate(user)

        response = self.client.create_measuring_instrument_argos_provision(
            self.measuring_instrument.serial,
            device_public_key=self.encoded_device_public_key,
            jetpack_version="jetpack version",
            jetson_version="jetson version",
            system_user_password="system_user_password_xyz",
            operation_mode=operation_mode,
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )

    def test_can_provision_without_operation_mode_in_request_data(self):
        user = CustomerUserFactory(permissions=["can_provision_argos_instrument"])
        self.client.force_authenticate(user)

        response = self.client.create_measuring_instrument_argos_provision(
            self.measuring_instrument.serial,
            device_public_key=self.encoded_device_public_key,
            jetpack_version="jetpack version",
            jetson_version="jetson version",
            system_user_password="system_user_password_xyz",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertIn("operation_mode", response.data)
        self.assertEqual(
            ArgosInstrumentStatus.default_operation_mode,
            response.data["operation_mode"],
        )

    def test_provision_completed_flag_is_true_if_provision_is_set_up(self):
        user = CustomerUserFactory()
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            owner=user.organization,
            set_up_provision=True,
        )
        self.client.force_authenticate(user)
        response = self.client.get_measuring_instrument(measuring_instrument.serial)
        self.assertTrue(response.data["is_provision_completed"])

    def test_provision_completed_flag_is_false_if_status_is_missing(self):
        user = CustomerUserFactory()
        measuring_instrument: MeasuringInstrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            owner=user.organization,
            set_up_provision=True,
        )
        measuring_instrument.status.delete()
        self.client.force_authenticate(user)
        response = self.client.get_measuring_instrument(measuring_instrument.serial)
        self.assertFalse(response.data["is_provision_completed"])

    def test_provision_completed_flag_is_false_if_device_key_is_missing(self):
        user = CustomerUserFactory()
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            owner=user.organization,
            set_up_provision=True,
        )
        measuring_instrument.device_public_key = ""
        measuring_instrument.save(update_fields=["device_public_key"])
        self.client.force_authenticate(user)
        response = self.client.get_measuring_instrument(measuring_instrument.serial)
        self.assertFalse(response.data["is_provision_completed"])

    @mock.patch("utils.aws.iot.IoTClient.remove_thing")
    @override_settings(AWS_IOT_THING_CRUD_ACTIONS_ENABLED=True)
    def test_can_deprovision(self, remove_thing_mock):
        """
        Test that a superuser can delete a measuring instrument provision instance
        """
        user = DistributorUserFactory(is_superuser=True)
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos", set_up_provision=True
        )

        self.assertTrue(measuring_instrument.is_provision_completed)

        self.client.force_authenticate(user)

        response = self.client.delete_measuring_instrument_argos_provision(
            measuring_instrument.serial
        )
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        measuring_instrument.refresh_from_db()
        self.assertFalse(measuring_instrument.is_provision_completed)
        self.assertTrue(remove_thing_mock.called)

    def test_can_not_deprovision_if_not_superuser(self):
        """
        Test that a non-superuser can not delete a measuring instrument
        provision instance
        """
        user = DistributorUserFactory()
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos", set_up_provision=True
        )

        self.client.force_authenticate(user)

        response = self.client.delete_measuring_instrument_argos_provision(
            measuring_instrument.serial
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_cannot_provision_mobile_online_without_teltonika_rms_info(self):
        user = CustomerUserFactory(permissions=["can_provision_argos_instrument"])
        self.client.force_authenticate(user)

        response = self.client.create_measuring_instrument_argos_provision(
            self.measuring_instrument.serial,
            device_public_key=self.encoded_device_public_key,
            jetpack_version="32.4.3",
            jetson_version="unknown",
            system_user_password="system_user_password",
            operation_mode=ArgosMeasuringInstrumentOperationMode.MOBILE_ONLINE.value,
        )

        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(response.data[0]["code"], "invalid_provisioning_data")
        self.assertEqual(
            response.data[0]["message"],
            "Mobile-Online mode is selected for device but teltonika_rms_info is not"
            " provided.",
        )

    def _add_rms_teltonika_provision_responses(self):
        mock_rms_id = 123456

        responses.add(
            "POST",
            "https://rms.teltonika-networks.com/api/devices/",
            json={"success": True, "meta": {"channel": "fake-private-channel"}},
            status=200,
        )
        responses.add(
            "GET",
            "https://rms.teltonika-networks.com/api/devices/?fields=id%2Cserial%2Cdescription&limit=5&q=1126493131",
            json={
                "success": True,
                "data": [],
            },
            status=200,
        )
        responses.add(
            "GET",
            "https://rms.teltonika-networks.com/api/devices/",
            json={
                "success": True,
                "data": [
                    {
                        "id": mock_rms_id,
                        "serial": "1126493131",
                    }
                ],
            },
            status=200,
        )

        # delete mock responses
        responses.add(
            responses.DELETE,
            "https://rms.teltonika-networks.com/api/devices/",
            json={
                "success": True,
                "meta": {"channel": "delete-fake-private-channel"},
            },
            status=200,
        )
        responses.add(
            "GET",
            "https://rms.teltonika-networks.com/status/channel/delete-fake-private-channel",
            json={
                "success": True,
                "data": {
                    mock_rms_id: [
                        {
                            "status": "completed",
                            "type": "text",
                            "value": "Device was removed successfully.",
                        }
                    ]
                },
            },
            status=200,
        )

        return mock_rms_id

    @responses.activate
    @override_settings(
        TELTONIKA_RMS_PAT="test",
        IGNORE_TELTONIKA_RMS_INFO_DURING_PROVISION=False,
    )
    def test_provisioning_mobile_online_device_registers_device_with_rms(
        self,
    ):
        mock_rms_id = self._add_rms_teltonika_provision_responses()

        user = CustomerUserFactory(permissions=["can_provision_argos_instrument"])
        self.client.force_authenticate(user)

        response = self.client.create_measuring_instrument_argos_provision(
            self.measuring_instrument.serial,
            device_public_key=self.encoded_device_public_key,
            jetpack_version="32.4.3",
            jetson_version="unknown",
            system_user_password="system_user_password",
            operation_mode=ArgosMeasuringInstrumentOperationMode.MOBILE_ONLINE.value,
            teltonika_gateway={
                "device_series": TeltonikaDeviceSeries.RUT,
                "serial": "1126493131",
                "mac": "001E42562D1B",
                "imei": "864677067688200",
                "name": "42_test_dtc",
                "password": "Satf5dJE8MOJ",
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

        self.assertTrue(
            MeasuringInstrument.objects.filter(
                instrument_type="argos",
                serial=self.measuring_instrument.serial,
                argos_status__teltonika_rms_info__rms_device_id=mock_rms_id,
            ).exists()
        )

    @responses.activate
    @override_settings(
        TELTONIKA_RMS_PAT="test",
        IGNORE_TELTONIKA_RMS_INFO_DURING_PROVISION=False,
    )
    def test_deprovisioning_device_unregisters_from_teltonika(self):
        # noinspection PyArgumentList
        teltonika_rms_info = InstrumentTeltonikaRMSInfo(
            **{
                "device_series": TeltonikaDeviceSeries.RUT,
                "serial": "1126493131",
                "mac": "001E42562D1B",
                "imei": "864677067688200",
                "name": "42_test_dtc",
                "password": "Satf5dJE8MOJ",
            }
        )
        # create and get mock response
        self._add_rms_teltonika_provision_responses()

        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            set_up_provision=True,
            set_up_provision__teltonika_rms_info=teltonika_rms_info,
            set_up_provision__operation_mode=ArgosMeasuringInstrumentOperationMode.MOBILE_ONLINE.value,
        )

        user = CustomerUserFactory(is_superuser=True)
        self.client.force_authenticate(user)

        response = self.client.delete_measuring_instrument_argos_provision(
            measuring_instrument.serial
        )
        self.assertEqual(
            response.status_code, status.HTTP_204_NO_CONTENT, response.data
        )
        self.assertIn(
            ("DELETE", "https://rms.teltonika-networks.com/api/devices/"),
            [(call.request.method, call.request.url) for call in responses.calls],
        )

    @responses.activate
    @override_settings(
        ARGOS_UI_DEFAULT_SSL_CERT={"cert": "cert", "private_key": "pkey"},
        AWS_SECRET_ARGOS_UI_SSL_CERT=None,
        AWS_IOT_USE_EXISTING_CERTIFICATE_ON_DEVICE_PROVISIONING=False,
        AWS_IOT_REVOKE_EXISTING_CERTIFICATE_ON_DEVICE_PROVISIONING=True,
        TELTONIKA_RMS_PAT="test",
        IGNORE_TELTONIKA_RMS_INFO_DURING_PROVISION=False,
        AWS_IOT_THING_CRUD_ACTIONS_ENABLED=True,
    )
    def test_provision_near_realtime_instrument(self):
        """
        Test provision a near-realtime device
        """
        mock_rms_id = self._add_rms_teltonika_provision_responses()
        operation_mode = ArgosMeasuringInstrumentOperationMode.NEAR_REAL_TIME.value
        user = CustomerUserFactory(permissions=["can_provision_argos_instrument"])
        self.client.force_authenticate(user)

        provision_kwargs = dict(
            device_public_key=self.encoded_device_public_key,
            jetpack_version="jetpack version",
            jetson_version="jetson version",
            system_user_password="system_user_password_xyz",
            operation_mode=operation_mode,
            teltonika_gateway={
                "device_series": TeltonikaDeviceSeries.RUT,
                "serial": "1126493131",
                "mac": "001E42562D1B",
                "imei": "864677067688200",
                "name": "42_test_dtc",
                "password": "Satf5dJE8MOJ",
            },
        )

        with open(
            os.path.join(os.path.dirname(__file__), "artifacts/aws_iot_cert.csr")
        ) as iot_csr_file:
            provision_kwargs["csr"] = iot_csr_file.read()

        exp_root_ca_map = {}
        for aws_iot_root_ca_url in settings.AWS_IOT_ROOT_CA_URLS:
            root_ca_name = urlparse(aws_iot_root_ca_url).path.rstrip("/").split("/")[-1]
            root_ca_body = f"<{root_ca_name}-content>"
            responses.add(
                responses.GET,
                aws_iot_root_ca_url,
                body=root_ca_body,
                status=200,
            )
            exp_root_ca_map[root_ca_name] = root_ca_body

        # @TODO: Buy localstack to mock AWS IoT and avoid mock.patch
        iot_cert = IotCertificate(arn="my-arn", id="my-id", pem="cert-data")
        with mock.patch(
            "measuring.configuration.provision.IoTClient",
        ) as IotClientMock, mock.patch(
            "measuring.models.IoTClient.remove_thing",
        ) as remove_thing_mock:
            iot_client = IotClientMock.return_value
            iot_client.create_certificate_for_thing.return_value = iot_cert
            response = self.client.create_measuring_instrument_argos_provision(
                self.measuring_instrument.serial, **provision_kwargs
            )
            self.assertTrue(remove_thing_mock.called)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        # Assure that the ArgosInstrumentStatus for the given instrument exists
        self.assertTrue(
            len(
                [
                    obj
                    for obj in ArgosInstrumentStatus.objects.filter(
                        measuring_instrument=self.measuring_instrument,
                        jetpack_version="jetpack version",
                        jetson_version="jetson version",
                        operation_mode=operation_mode,
                        teltonika_rms_info__rms_device_id=mock_rms_id,
                    )
                    if obj.system_user_password == "system_user_password_xyz"
                ]
            )
            == 1
        )
        self._assert_provision_response_data(
            response.data,
            self.measuring_instrument,
            operation_mode,
            iot_cert,
            exp_root_ca_map,
        )

    @responses.activate
    @override_settings(
        ARGOS_UI_DEFAULT_SSL_CERT={"cert": "cert", "private_key": "pkey"},
        AWS_SECRET_ARGOS_UI_SSL_CERT=None,
        AWS_IOT_USE_EXISTING_CERTIFICATE_ON_DEVICE_PROVISIONING=False,
        AWS_IOT_REVOKE_EXISTING_CERTIFICATE_ON_DEVICE_PROVISIONING=True,
        TELTONIKA_RMS_PAT="test",
        IGNORE_TELTONIKA_RMS_INFO_DURING_PROVISION=False,
        AWS_IOT_THING_CRUD_ACTIONS_ENABLED=True,
    )
    def test_provision_mobile_lte_mytd_instrument(self):
        """
        Test provision a mobile MYTD LTE device
        """
        mock_rms_id = self._add_rms_teltonika_provision_responses()
        operation_mode = ArgosMeasuringInstrumentOperationMode.MOBILE_LTE_MYTD.value
        user = CustomerUserFactory(permissions=["can_provision_argos_instrument"])
        self.client.force_authenticate(user)

        provision_kwargs = dict(
            device_public_key=self.encoded_device_public_key,
            jetpack_version="jetpack version",
            jetson_version="jetson version",
            system_user_password="system_user_password_xyz",
            operation_mode=operation_mode,
            teltonika_gateway={
                "device_series": TeltonikaDeviceSeries.RUT,
                "serial": "1126493131",
                "mac": "001E42562D1B",
                "imei": "864677067688200",
                "name": "42_test_dtc",
                "password": "Satf5dJE8MOJ",
            },
        )

        with open(
            os.path.join(os.path.dirname(__file__), "artifacts/aws_iot_cert.csr")
        ) as iot_csr_file:
            provision_kwargs["csr"] = iot_csr_file.read()

        exp_root_ca_map = {}
        for aws_iot_root_ca_url in settings.AWS_IOT_ROOT_CA_URLS:
            root_ca_name = urlparse(aws_iot_root_ca_url).path.rstrip("/").split("/")[-1]
            root_ca_body = f"<{root_ca_name}-content>"
            responses.add(
                responses.GET,
                aws_iot_root_ca_url,
                body=root_ca_body,
                status=200,
            )
            exp_root_ca_map[root_ca_name] = root_ca_body

        # @TODO: Buy localstack to mock AWS IoT and avoid mock.patch
        iot_cert = IotCertificate(arn="my-arn", id="my-id", pem="cert-data")
        with mock.patch(
            "measuring.configuration.provision.IoTClient",
        ) as IotClientMock, mock.patch(
            "measuring.models.IoTClient.remove_thing",
        ) as remove_thing_mock:
            iot_client = IotClientMock.return_value
            iot_client.create_certificate_for_thing.return_value = iot_cert
            response = self.client.create_measuring_instrument_argos_provision(
                self.measuring_instrument.serial, **provision_kwargs
            )
            self.assertTrue(remove_thing_mock.called)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        # Assure that the ArgosInstrumentStatus for the given instrument exists
        self.assertTrue(
            len(
                [
                    obj
                    for obj in ArgosInstrumentStatus.objects.filter(
                        measuring_instrument=self.measuring_instrument,
                        jetpack_version="jetpack version",
                        jetson_version="jetson version",
                        operation_mode=operation_mode,
                        teltonika_rms_info__rms_device_id=mock_rms_id,
                    )
                    if obj.system_user_password == "system_user_password_xyz"
                ]
            )
            == 1
        )
        self._assert_provision_response_data(
            response.data,
            self.measuring_instrument,
            operation_mode,
            iot_cert,
            exp_root_ca_map,
        )


class MeasuringInstrumentArgosConfigurationAPITests(APITestCase):
    """
    Test suite for ARGOS measuring instrument configuration API endpoint
    """

    client_class = MeasuringAPIClient

    def _get_config_hyperlink_identity_url(
        self, response, measuring_instrument_serial, config_pk
    ):
        return response.wsgi_request.build_absolute_uri(
            reverse(
                "v1:measuring:measuring-instruments-argos-configurations-detail",
                kwargs={
                    "measuring_instrument_serial": measuring_instrument_serial,
                    "pk": config_pk,
                },
            )
        )

    def test_list_measuring_instrument_configs_num_queries(self):
        """Test that selecting related entities (`MeasuringInstrument`, ...) work"""
        user = CustomerUserFactory()
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            owner=user.organization,
        )
        self.client.force_authenticate(user)
        with self.assertNumQueries(2):
            self.client.get_measuring_instrument_argos_configurations(
                measuring_instrument.serial
            )

    def test_can_create_measuring_instrument_config_if_provision_is_set_up(
        self,
    ):
        user = CustomerUserFactory()
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            owner=user.organization,
            set_up_provision=True,
        )
        self.client.force_authenticate(user)
        response = self.client.create_measuring_instrument_argos_configuration(
            measuring_instrument.serial,
            gui_username="test",
            gui_password="test",
            gui_customer_name="test",
            gui_customer_description="test",
            distance_measurement=True,
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        try:
            created_config = ArgosInstrumentConfiguration.objects.get(
                measuring_instrument=measuring_instrument
            )
        except ArgosInstrumentConfiguration.DoesNotExist as exc:
            self.fail(exc)

        self.assertEqual(
            response.data,
            {
                "id": created_config.id,
                "url": self._get_config_hyperlink_identity_url(
                    response, measuring_instrument.serial, created_config.id
                ),
                "measuring_instrument": response.wsgi_request.build_absolute_uri(
                    reverse(
                        "v1:measuring:measuring-instrument-detail",
                        kwargs={
                            "serial": measuring_instrument.serial,
                        },
                    )
                ),
                "measuring_instrument_serial": measuring_instrument.serial,
                "instrument_type": measuring_instrument.instrument_type,
                "gui_username": "test",
                "gui_password": "test",
                "gui_customer_name": "test",
                "gui_customer_description": "test",
                "distance_measurement": True,
                "file": response.wsgi_request.build_absolute_uri(
                    created_config.file.url
                ),
                "creator": response.wsgi_request.build_absolute_uri(
                    reverse("v1:accounts:user-detail", kwargs={"pk": user.id})
                ),
                "created_at": created_config.created_at.isoformat().replace(
                    "+00:00", "Z"
                ),
            },
        )

    def test_can_not_create_measuring_instrument_config_if_provision_is_not_set_up(
        self,
    ):
        user = CustomerUserFactory()
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos", owner=user.organization
        )
        self.client.force_authenticate(user)
        response = self.client.create_measuring_instrument_argos_configuration(
            measuring_instrument.serial,
            gui_username="test",
            gui_password="test",
            gui_customer_name="test",
            gui_customer_description="test",
        )
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["code"], "missing_provision")

    def test_can_delete_measuring_instrument_config_if_caller_is_owner(self):
        user = CustomerUserFactory()
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            owner=user.organization,
            set_up_provision=True,
        )
        self.client.force_authenticate(user)
        measuring_instrument_config = (
            self.client.create_measuring_instrument_argos_configuration(
                measuring_instrument.serial,
                gui_username="test",
                gui_password="test",
                gui_customer_name="test",
                gui_customer_description="test",
                distance_measurement=True,
            )
        )
        measuring_instrument_config.render()
        measuring_instrument_config = json.loads(measuring_instrument_config.content)
        response = self.client.delete_measuring_instrument_argos_configuration(
            measuring_instrument.serial, measuring_instrument_config.get("id")
        )
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

    def test_superuser_can_delete_measuring_instrument_config_but_not_owner(
        self,
    ):
        # TODO:
        superuser = DistributorUserFactory(is_superuser=True)
        customer_user = CustomerUserFactory()
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            owner=customer_user.organization,
            set_up_provision=True,
        )
        self.client.force_authenticate(customer_user)
        measuring_instrument_config = (
            self.client.create_measuring_instrument_argos_configuration(
                measuring_instrument.serial,
                gui_username="test",
                gui_password="test",
                gui_customer_name="test",
                gui_customer_description="test",
                distance_measurement=True,
            )
        )
        measuring_instrument_config.render()
        measuring_instrument_config = json.loads(measuring_instrument_config.content)

        self.client.force_authenticate(superuser)
        response = self.client.delete_measuring_instrument_argos_configuration(
            measuring_instrument.serial,
            measuring_instrument_config.get("id"),
        )
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

    def test_can_not_create_measuring_instrument_config_if_not_instrument_owner(
        self,
    ):
        user = CustomerUserFactory()
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos", set_up_provision=True
        )
        self.client.force_authenticate(user)
        response = self.client.create_measuring_instrument_argos_configuration(
            measuring_instrument.serial,
            gui_username="test",
            gui_password="test",
            gui_customer_name="test",
            gui_customer_description="test",
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_distributor_can_create_measuring_instrument_config_for_customer(
        self,
    ):
        distributor_user = DistributorUserFactory()
        measuring_instrument = MeasuringInstrumentFactory(
            owner__parent_distributor=distributor_user.organization,
            instrument_type="argos",
            set_up_provision=True,
        )
        self.client.force_authenticate(distributor_user)
        response = self.client.create_measuring_instrument_argos_configuration(
            measuring_instrument.serial,
            gui_username="test",
            gui_password="test",
            gui_customer_name="test",
            gui_customer_description="test",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_can_list_own_measuring_instrument_configurations(self):
        user = CustomerUserFactory()
        measuring_instrument = MeasuringInstrumentFactory(
            owner=user.organization,
            instrument_type="argos",
            set_up_provision=True,
        )
        user_configs = ArgosInstrumentConfigurationFactory.create_batch(
            size=2, measuring_instrument=measuring_instrument, creator=user
        )
        self.client.force_authenticate(user)
        response = self.client.get_measuring_instrument_argos_configurations(
            measuring_instrument.serial
        )
        self.assertEqual(len(response.data), len(user_configs))
        for i, user_config in enumerate(
            sorted(user_configs, key=attrgetter("created_at"), reverse=True)
        ):
            self.assertEqual(
                response.data[i]["url"],
                self._get_config_hyperlink_identity_url(
                    response, measuring_instrument.serial, user_config.id
                ),
            )

    def test_can_not_list_foreign_measuring_instrument_configurations(self):
        user = CustomerUserFactory()
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos", set_up_provision=True
        )
        ArgosInstrumentConfigurationFactory.create_batch(
            size=2, measuring_instrument=measuring_instrument
        )
        self.client.force_authenticate(user)
        response = self.client.get_measuring_instrument_argos_configurations(
            measuring_instrument.serial
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_can_not_list_foreign_configurations_of_own_measuring_instrument(
        self,
    ):
        user = CustomerUserFactory()
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            set_up_provision=True,
            owner=user.organization,
        )
        ArgosInstrumentConfigurationFactory.create_batch(
            size=2, measuring_instrument=measuring_instrument
        )
        self.client.force_authenticate(user)
        response = self.client.get_measuring_instrument_argos_configurations(
            measuring_instrument.serial
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 0)

    def test_distributor_can_list_measuring_instrument_configurations_from_customer(
        self,
    ):
        distributor_user = DistributorUserFactory()
        measuring_instrument = MeasuringInstrumentFactory(
            owner__parent_distributor=distributor_user.organization,
            instrument_type="argos",
            set_up_provision=True,
        )
        user_configs = ArgosInstrumentConfigurationFactory.create_batch(
            size=2,
            measuring_instrument=measuring_instrument,
            creator=distributor_user,
        )
        self.client.force_authenticate(distributor_user)
        response = self.client.get_measuring_instrument_argos_configurations(
            measuring_instrument.serial
        )
        self.assertEqual(len(response.data), len(user_configs))
        for i, user_config in enumerate(
            sorted(user_configs, key=attrgetter("created_at"), reverse=True)
        ):
            self.assertEqual(
                response.data[i]["url"],
                self._get_config_hyperlink_identity_url(
                    response, measuring_instrument.serial, user_config.id
                ),
            )

    def test_can_get_own_measuring_instrument_configuration(self):
        user = CustomerUserFactory()
        config = ArgosInstrumentConfigurationFactory(
            measuring_instrument__owner=user.organization,
            measuring_instrument__set_up_provision=True,
            creator=user,
        )
        self.client.force_authenticate(user)
        response = self.client.get_measuring_instrument_argos_configuration(
            config.id, config.measuring_instrument.serial
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_can_not_get_foreign_measuring_instrument_configuration(self):
        user = CustomerUserFactory()
        config = ArgosInstrumentConfigurationFactory(
            measuring_instrument__set_up_provision=True
        )
        self.client.force_authenticate(user)
        response = self.client.get_measuring_instrument_argos_configuration(
            config.id, config.measuring_instrument.serial
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_can_not_get_foreign_configuration_of_own_measuring_instrument(
        self,
    ):
        user = CustomerUserFactory()
        config = ArgosInstrumentConfigurationFactory(
            measuring_instrument__set_up_provision=True,
            measuring_instrument__owner=user.organization,
        )
        self.client.force_authenticate(user)
        response = self.client.get_measuring_instrument_argos_configuration(
            config.id, config.measuring_instrument.serial
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_distributor_can_get_measuring_instrument_configuration_for_customer(
        self,
    ):
        distributor_user = DistributorUserFactory()
        config = ArgosInstrumentConfigurationFactory(
            measuring_instrument__owner__parent_distributor=distributor_user.organization,
            measuring_instrument__set_up_provision=True,
            creator=distributor_user,
        )
        self.client.force_authenticate(distributor_user)
        response = self.client.get_measuring_instrument_argos_configuration(
            config.id, config.measuring_instrument.serial
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_get_measuring_instrument_includes_nested_owner(self):
        """
        Test that a response for listing / retrieving includes the nested owner if the
        """
        user = CustomerUserFactory()
        config = ArgosInstrumentConfigurationFactory(
            measuring_instrument__owner=user.organization,
            measuring_instrument__set_up_provision=True,
            creator=user,
        )
        self.client.force_authenticate(user)
        response = self.client.get_measuring_instrument_argos_configuration(
            config.id, config.measuring_instrument.serial
        )
        self.assertEqual(
            response.data["creator"],
            {
                "url": response.wsgi_request.build_absolute_uri(
                    reverse(
                        "v1:accounts:user-detail",
                        kwargs={"pk": config.creator.id},
                    )
                ),
                "id": config.creator.id,
                "email": config.creator.email,
            },
        )

    def test_download_file_on_create(self):
        """
        Test that downloading a file using the `download-file` query parameter when
        creating a new config is possible
        """
        user = CustomerUserFactory()
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            owner=user.organization,
            set_up_provision=True,
        )
        self.client.force_authenticate(user)
        response = self.client.create_measuring_instrument_argos_configuration(
            measuring_instrument.serial,
            download_file=True,
            gui_username="test",
            gui_password="test",
            gui_customer_name="test",
            gui_customer_description="test",
            distance_measurement=True,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        json_content = json.loads(response.getvalue().decode("utf-8"))
        self.assertTrue("content" in json_content)
        self.assertTrue("signature" in json_content)

    def test_create_configuration_can_set_super_user_fields_if_caller_is_superuser(
        self,
    ):
        """
        Test that a superuser can create a configuration and set some special fields
        """
        superuser = DistributorUserFactory(is_superuser=True)
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            owner=superuser.organization,
            set_up_provision=True,
        )
        self.client.force_authenticate(superuser)
        response = self.client.create_measuring_instrument_argos_configuration(
            measuring_instrument.serial,
            gui_username="test",
            gui_password="test",
            gui_customer_name="test",
            gui_customer_description="test",
            debug_mode=False,
            record_video=True,
            video_quality="low",
            battery_type=5,
            battery_ta_hours=48,
            battery_standby_hours=48,
            battery_count=2,
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        self.assertEqual(response.data["debug_mode"], False)
        self.assertEqual(response.data["record_video"], True)
        self.assertEqual(response.data["battery_type"], 5)
        self.assertEqual(response.data["video_quality"], "low")
        self.assertEqual(response.data["battery_ta_hours"], 48)
        self.assertEqual(response.data["battery_standby_hours"], 48)
        self.assertEqual(response.data["battery_count"], 2)

        try:
            created_config = ArgosInstrumentConfiguration.objects.get(
                measuring_instrument=measuring_instrument
            )
        except ArgosInstrumentConfiguration.DoesNotExist as exc:
            self.fail(exc)

        self.assertEqual(created_config.debug_mode, False)
        self.assertEqual(created_config.record_video, True)
        self.assertEqual(created_config.video_quality, "low")
        self.assertEqual(created_config.battery_type, 5)
        self.assertEqual(created_config.battery_ta_hours, 48)
        self.assertEqual(created_config.battery_standby_hours, 48)
        self.assertEqual(created_config.battery_count, 2)

    def test_create_configuration_super_user_not_allowed_if_video_quality_is_missing(
        self,
    ):
        """
        Test that a superuser can not create a configuration if record_video is
        enabled but video_quality is empty
        """
        superuser = DistributorUserFactory(is_superuser=True)
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            owner=superuser.organization,
            set_up_provision=True,
        )
        self.client.force_authenticate(superuser)
        response = self.client.create_measuring_instrument_argos_configuration(
            measuring_instrument.serial,
            gui_username="test",
            gui_password="test",
            gui_customer_name="test",
            gui_customer_description="test",
            debug_mode=False,
            record_video=True,
            battery_type=5,
            battery_ta_hours=48,
            battery_standby_hours=48,
            battery_count=2,
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_configuration_cannot_set_superuser_fields_if_caller_user(
        self,
    ):
        """
        Test that a non superuser can not create a configuration and set some
        special fields
        """
        user = CustomerUserFactory(is_superuser=False)
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            owner=user.organization,
            set_up_provision=True,
        )
        self.client.force_authenticate(user)
        response = self.client.create_measuring_instrument_argos_configuration(
            measuring_instrument.serial,
            gui_username="test",
            gui_password="test",
            gui_customer_name="test",
            gui_customer_description="test",
            debug_mode=False,
            record_video=True,
            battery_type=5,
            battery_ta_hours=48,
            battery_standby_hours=48,
            battery_count=2,
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        self.assertNotIn("debug_mode", response.data)
        self.assertNotIn("record_video", response.data)
        self.assertNotIn("battery_type", response.data)
        self.assertNotIn("battery_ta_hours", response.data)
        self.assertNotIn("battery_standby_hours", response.data)
        self.assertNotIn("battery_count", response.data)

        try:
            created_config = ArgosInstrumentConfiguration.objects.get(
                measuring_instrument=measuring_instrument
            )
        except ArgosInstrumentConfiguration.DoesNotExist as exc:
            self.fail(exc)

        self.assertEqual(created_config.debug_mode, False)
        self.assertEqual(created_config.record_video, False)
        self.assertEqual(created_config.battery_type, 3)
        self.assertEqual(created_config.battery_ta_hours, 24)
        self.assertEqual(created_config.battery_standby_hours, 72)
        self.assertEqual(created_config.battery_count, 1)

    def test_can_not_create_measuring_instrument_config_if_device_is_permanent(
        self,
    ):
        operation_mode = ARGOS_OPERATION_MODE_PERMANENT
        user = CustomerUserFactory()
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            owner=user.organization,
            set_up_provision=True,
            set_up_provision__operation_mode=operation_mode,
        )
        self.client.force_authenticate(user)
        response = self.client.create_measuring_instrument_argos_configuration(
            measuring_instrument.serial,
            gui_username="test",
            gui_password="test",
            gui_customer_name="test",
            gui_customer_description="test",
            distance_measurement=True,
        )
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["code"], "not_supported")


class MeasuringInstrumentPatchAPITests(APITestCase):
    """
    Test suite for ARGOS measuring instrument patch API endpoint
    """

    client_class = MeasuringAPIClient

    def setUp(self) -> None:
        self.user = CustomerUserFactory(is_superuser=False)
        self.foreign_user = CustomerUserFactory(is_superuser=False)
        self.superuser = DistributorUserFactory(is_superuser=True)
        self.measuring_instrument_user = MeasuringInstrumentFactory(
            instrument_type="argos",
            version="1.0.0",
            owner=self.user.organization,
            set_up_provision=True,
        )
        self.measuring_instrument_foreign_user = MeasuringInstrumentFactory(
            instrument_type="argos",
            version="1.0.0",
            owner=self.foreign_user.organization,
            set_up_provision=True,
        )
        self.user_patches = MeasuringInstrumentPatchFactory.create_batch(
            measuring_instrument=self.measuring_instrument_user,
            patch__instrument_type="argos",
            patch__version_expr=">0.1.0",
            file__data=b"patch_data",
            size=2,
        )
        self.foreign_user_patches = MeasuringInstrumentPatchFactory.create_batch(
            measuring_instrument=self.measuring_instrument_foreign_user,
            patch__instrument_type="argos",
            patch__version_expr=">0.1.0",
            file__data=b"patch_data",
            size=2,
        )
        self.patch_file = SimpleUploadedFile(
            "file.exe",
            b"file_content",
            content_type="application/vnd.microsoft.portable-executable",
        )

    def _test_response_data(self, response_data, **kwargs):
        for key, value in kwargs.items():
            if key in ["created_at", "updated_at"]:
                value = value.isoformat().replace("+00:00", "Z")
            elif key == "patch":
                self._test_response_data(response_data.pop(key), **value)
                continue
            self.assertEqual(value, response_data.pop(key))
        self.assertEqual({}, response_data)

    def _test_response_data_superuser(self, response, measuring_instrument_patch):
        patch = measuring_instrument_patch.patch
        measuring_instrument = measuring_instrument_patch.measuring_instrument
        self.assertTrue(
            {"signature", "content"} == set(response.data.pop("configuration_data"))
        )
        self._test_response_data(
            response.data,
            url=response.wsgi_request.build_absolute_uri(
                self.client.get_measuring_instrument_patch_url(
                    patch.id,
                    measuring_instrument.serial,
                )
            ),
            id=measuring_instrument_patch.id,
            patch={
                "url": response.wsgi_request.build_absolute_uri(
                    PatchAPIClient.get_patch_url(patch.id)
                ),
                "id": patch.id,
                "level": patch.level,
                "version_expr": patch.version_expr,
                "description": patch.description,
            },
            file=(
                response.wsgi_request.build_absolute_uri(
                    measuring_instrument_patch.file.url
                )
                if measuring_instrument_patch.file
                else None
            ),
            applied=measuring_instrument_patch.applied,
            created_at=measuring_instrument_patch.created_at,
            updated_at=measuring_instrument_patch.updated_at,
            system_user_passwords=measuring_instrument_patch.get_system_user_passwords(),
            old_system_user_password=measuring_instrument.status.system_user_password,
            new_system_user_password=measuring_instrument_patch.new_system_user_password,
        )

    def test_user_can_list_own_measuring_instrument_patches(self):
        self.client.force_authenticate(self.user)
        response = self.client.get_measuring_instrument_patches(
            self.measuring_instrument_user.serial
        )
        self.assertEqual(status.HTTP_200_OK, response.status_code)
        self.assertEqual(len(self.user_patches), len(response.data))

    def test_user_can_not_list_foreign_measuring_instrument_patches(self):
        self.client.force_authenticate(self.user)
        response = self.client.get_measuring_instrument_patches(
            self.measuring_instrument_foreign_user.serial
        )
        self.assertEqual(status.HTTP_404_NOT_FOUND, response.status_code)

    def test_superuser_can_list_foreign_measuring_instrument_patches(self):
        self.client.force_authenticate(self.superuser)
        response = self.client.get_measuring_instrument_patches(
            self.measuring_instrument_user.serial
        )
        self.assertEqual(status.HTTP_200_OK, response.status_code)
        self.assertEqual(len(self.user_patches), len(response.data))

    def test_user_can_get_own_measuring_instrument_patch(self):
        self.client.force_authenticate(self.user)
        measuring_instrument_patch = self.user_patches[0]
        patch = measuring_instrument_patch.patch
        response = self.client.get_measuring_instrument_patch(
            patch.id, self.measuring_instrument_user.serial
        )
        self.assertEqual(status.HTTP_200_OK, response.status_code)
        self._test_response_data(
            response.data,
            url=response.wsgi_request.build_absolute_uri(
                self.client.get_measuring_instrument_patch_url(
                    patch.id,
                    self.measuring_instrument_user.serial,
                )
            ),
            id=measuring_instrument_patch.id,
            patch={
                "url": response.wsgi_request.build_absolute_uri(
                    PatchAPIClient.get_patch_url(patch.id)
                ),
                "id": patch.id,
                "level": patch.level,
                "version_expr": patch.version_expr,
                "description": patch.description,
            },
            file=(
                response.wsgi_request.build_absolute_uri(
                    measuring_instrument_patch.file.url
                )
                if measuring_instrument_patch.file
                else None
            ),
            applied=measuring_instrument_patch.applied,
            created_at=measuring_instrument_patch.created_at,
            updated_at=measuring_instrument_patch.updated_at,
        )

    def test_user_can_not_get_foreign_measuring_instrument_patch(self):
        self.client.force_authenticate(self.user)
        response = self.client.get_measuring_instrument_patch(
            self.foreign_user_patches[0].patch.id,
            self.measuring_instrument_foreign_user.serial,
        )
        self.assertEqual(status.HTTP_404_NOT_FOUND, response.status_code)

    def test_superuser_can_get_foreign_measuring_instrument_patch(self):
        self.client.force_authenticate(self.superuser)
        measuring_instrument_patch = self.foreign_user_patches[0]
        patch = measuring_instrument_patch.patch
        response = self.client.get_measuring_instrument_patch(
            patch.id, self.measuring_instrument_foreign_user.serial
        )
        self.assertEqual(status.HTTP_200_OK, response.status_code)
        self._test_response_data_superuser(response, measuring_instrument_patch)

    def test_user_can_not_upload_measuring_instrument_patch_file(self):
        patch = PatchFactory(instrument_type="argos")
        self.client.force_authenticate(self.user)
        response = self.client.upload_measuring_instrument_patch(
            patch.id, self.measuring_instrument_user.serial, self.patch_file
        )
        self.assertEqual(status.HTTP_403_FORBIDDEN, response.status_code)

    def test_superuser_can_upload_measuring_instrument_patch_file(self):
        patch = PatchFactory(instrument_type="argos")
        self.client.force_authenticate(self.superuser)
        response = self.client.upload_measuring_instrument_patch(
            patch.id, self.measuring_instrument_user.serial, self.patch_file
        )
        self.assertEqual(status.HTTP_200_OK, response.status_code)
        measuring_instrument_patch_qs = MeasuringInstrumentPatch.objects.filter(
            patch=patch, measuring_instrument=self.measuring_instrument_user
        )
        self.assertTrue(measuring_instrument_patch_qs.exists())
        self._test_response_data_superuser(
            response, measuring_instrument_patch_qs.get()
        )

    def test_upload_not_provisioned_measuring_instrument_patch_returns_bad_request(
        self,
    ):
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            version="1.0.0",
            owner=self.user.organization,
            set_up_provision=False,
        )
        patch = PatchFactory(instrument_type="argos", version_expr=">0.1.0")
        self.client.force_authenticate(self.superuser)
        response = self.client.upload_measuring_instrument_patch(
            patch.id, measuring_instrument.serial, self.patch_file
        )
        self.assertEqual(status.HTTP_400_BAD_REQUEST, response.status_code)
        self.assertEqual("instrument_not_provisioned", response.data[0]["code"])

    def test_upload_measuring_instrument_patch_with_different_instrument_type_returns_bad_request(  # noqa: B950
        self,
    ):
        patch = PatchFactory(instrument_type="airgreen", version_expr=">0.1.0")
        self.client.force_authenticate(self.superuser)
        response = self.client.upload_measuring_instrument_patch(
            patch.id, self.measuring_instrument_user.serial, self.patch_file
        )
        self.assertEqual(status.HTTP_404_NOT_FOUND, response.status_code)

    def test_upload_measuring_instrument_patch_with_different_version_returns_bad_request(  # noqa: B950
        self,
    ):
        patch = PatchFactory(instrument_type="argos", version_expr=">2.1.0")
        self.client.force_authenticate(self.superuser)
        response = self.client.upload_measuring_instrument_patch(
            patch.id, self.measuring_instrument_user.serial, self.patch_file
        )
        self.assertEqual(status.HTTP_400_BAD_REQUEST, response.status_code)
        self.assertEqual("instrument_version_does_not_match", response.data[0]["code"])

    def test_user_can_not_confirm_measuring_instrument_patch(self):
        self.client.force_authenticate(self.user)
        response = self.client.confirm_measuring_instrument_patch(
            self.user_patches[0].patch.id, self.measuring_instrument_user.serial
        )
        self.assertEqual(status.HTTP_403_FORBIDDEN, response.status_code)

    def test_superuser_can_confirm_measuring_instrument_patch(self):
        self.client.force_authenticate(self.superuser)
        measuring_instrument_patch = self.user_patches[0]
        self.assertFalse(measuring_instrument_patch.applied)
        self.assertEqual(
            measuring_instrument_patch.old_system_user_password,
            self.measuring_instrument_user.status.system_user_password,
        )
        response = self.client.confirm_measuring_instrument_patch(
            measuring_instrument_patch.patch.id,
            self.measuring_instrument_user.serial,
        )
        self.assertEqual(status.HTTP_204_NO_CONTENT, response.status_code)
        measuring_instrument_patch.refresh_from_db()
        self.measuring_instrument_user.refresh_from_db()
        self.assertTrue(measuring_instrument_patch.applied)
        self.assertEqual(
            measuring_instrument_patch.new_system_user_password,
            self.measuring_instrument_user.status.system_user_password,
        )

    def test_confirm_not_provisioned_measuring_instrument_patch_returns_bad_request(
        self,
    ):
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos",
            version="1.0.0",
            owner=self.user.organization,
            set_up_provision=False,
        )
        measuring_instrument_patch = MeasuringInstrumentPatchFactory(
            measuring_instrument=measuring_instrument,
            patch__instrument_type="argos",
            patch__version_expr=">0.1.0",
        )
        self.client.force_authenticate(self.superuser)
        response = self.client.confirm_measuring_instrument_patch(
            measuring_instrument_patch.patch.id, measuring_instrument.serial
        )
        self.assertEqual(status.HTTP_400_BAD_REQUEST, response.status_code)
        self.assertEqual("instrument_not_provisioned", response.data[0]["code"])

    def test_confirm_already_confirmed_measuring_instrument_patch_returns_bad_request(
        self,
    ):
        self.user_patches[0].confirm()
        self.assertTrue(self.user_patches[0].applied)
        self.client.force_authenticate(self.superuser)
        response = self.client.confirm_measuring_instrument_patch(
            self.user_patches[0].patch.id,
            self.user_patches[0].measuring_instrument.serial,
        )
        self.assertEqual(status.HTTP_400_BAD_REQUEST, response.status_code)
        self.assertEqual("already_confirmed", response.data[0]["code"])


class AirGreenMeasurementsAPITests(
    MeasurementsAPITestsResponseFieldsMixin, APITestCase
):
    client_class = MeasuringAPIClient

    def test_get_measurement_response_fields(self):
        """
        Test that fields in response for getting a measurement
        """
        user: User = CustomerUserFactory()
        instrument = MeasuringInstrumentFactory(owner=user.organization)
        measurement: AirGreenMeasurement = AirGreenMeasurementFactory(
            creator=user, data_set__measuring_instrument=instrument
        )
        self.client.force_authenticate(user)
        response = self.client.get_airgreen_measurement(measurement.id)
        self._test_response_fields(
            response.data,
            response.wsgi_request,
            measurement=measurement,
            user=user,
            instrument=instrument,
            extra_fields={"data_sets"},
        )
