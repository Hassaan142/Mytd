import os.path
from pathlib import Path

import typing
from django.core.files import File
from rest_framework import status
from rest_framework.reverse import reverse
from rest_framework.test import APITestCase, APIClient

from accounts.tests.factory import DistributorUserFactory
from measuring.tests.factory import MeasuringInstrumentFactory
from system.models import Update
from utils.tests import AuthAPIClientMixin, APIClientUploadFileMixin


class UpdateAPIClientMixin(APIClientUploadFileMixin):
    """
    API client functionality for measuring app
    """

    get: typing.Callable
    put: typing.Callable
    patch: typing.Callable
    post: typing.Callable
    delete: typing.Callable

    @staticmethod
    def get_updates_url():
        return reverse("v1:system:update-list")

    @staticmethod
    def get_update_url(version):
        return reverse("v1:system:update-detail", kwargs={"version": version})

    def get_updates(self):
        url = self.get_updates_url()
        return self.get(url)

    def get_update(self, version):
        url = self.get_update_url(version)
        return self.get(url)

    def create_update(self, version, **kwargs):
        return self.update_update(version, **kwargs)

    def update_update(self, version, **kwargs):
        url = self.get_update_url(version)
        return self.put(url, data=kwargs, format="json")

    def change_update(self, version, **kwargs):
        url = self.get_update_url(version)
        return self.patch(url, data=kwargs, format="json")

    def delete_update(self, version):
        url = self.get_update_url(version)
        return self.delete(url, format="json")


class UpdateAPIClient(AuthAPIClientMixin, UpdateAPIClientMixin, APIClient):
    """MeasuringInstrumentPatch
    API client for patch model
    """


class UpdateSuperuserAPITests(APITestCase):
    """
    Test suite for `system.Update` API endpoints called from a superuser
    """

    client_class = UpdateAPIClient
    _N_UPDATE_1_ALLOCATED_INSTRUMENTS = 3

    def setUp(self) -> None:
        self.sample_argos_update_fp = os.path.join(
            Path(__file__).resolve().parent.parent,
            "data/sample_argos_update.zip",
        )
        self.superuser = DistributorUserFactory(is_superuser=True)
        self.update_1 = Update.objects.create(
            version="v0.1.0",
            instrument_type="argos",
            version_expr=">0.1.0",
            description="test1",
            file=File(open(self.sample_argos_update_fp, "rb")),
        )
        self.update_2 = Update.objects.create(
            version="0.0.0",
            instrument_type="airgreen",
            version_expr=">0.0.0",
            description="test2",
            file=File(open(self.sample_argos_update_fp, "rb")),
        )
        # Allocate patch 1 to three measuring instrument
        self.measuring_instruments = MeasuringInstrumentFactory.create_batch(
            size=self._N_UPDATE_1_ALLOCATED_INSTRUMENTS,
            version="1.0.0",
            instrument_type="argos",
            set_up_provision=True,
        )
        self.measuring_instrument_updates = [
            self.update_1.allocate_for_instrument(measuring_instrument)
            for measuring_instrument in self.measuring_instruments
        ]
        self.client.force_authenticate(self.superuser)

    def _test_response_data(self, response, **kwargs):
        for key, value in kwargs.items():
            if key in ["created_at", "updated_at"]:
                value = value.isoformat().replace("+00:00", "Z")
            elif key == "uuid":
                value = str(value)
            self.assertEqual(value, response.data.pop(key))
        response.data.pop("file")
        self.assertEqual({}, response.data)

    def test_can_list_updates(self):
        response = self.client.get_updates()
        self.assertEqual(status.HTTP_200_OK, response.status_code)
        self.assertEqual(len(response.data), 2)

    def test_can_get_update(self):
        response = self.client.get_update(self.update_1.version)
        self.assertEqual(status.HTTP_200_OK, response.status_code)
        self._test_response_data(
            response,
            url=response.wsgi_request.build_absolute_uri(
                self.client.get_update_url(self.update_1.version)
            ),
            id=self.update_1.id,
            uuid=self.update_1.uuid,
            version="v0.1.0",
            instrument_type="argos",
            version_expr=">0.1.0",
            description="test1",
            created_at=self.update_1.created_at,
            updated_at=self.update_1.updated_at,
            num_instruments_allocated=self._N_UPDATE_1_ALLOCATED_INSTRUMENTS,
        )

    def test_can_create_update(self):
        response = self.client.create_update(
            version="v1.0.0",
            instrument_type="argos",
            version_expr=">=1.0.0",
            description="test2",
        )
        self.assertEqual(status.HTTP_201_CREATED, response.status_code)
        update = Update.objects.get(instrument_type="argos", version="v1.0.0")
        self._test_response_data(
            response,
            url=response.wsgi_request.build_absolute_uri(
                self.client.get_update_url(update.version)
            ),
            id=update.id,
            uuid=update.uuid,
            version="v1.0.0",
            instrument_type="argos",
            version_expr=">=1.0.0",
            description="test2",
            created_at=update.created_at,
            updated_at=update.updated_at,
        )

    def test_can_update_update(self):
        response = self.client.update_update(
            version=self.update_1.version,
            instrument_type="argos",
            version_expr=">2.0.0",
            description="test4",
        )
        self.assertEqual(status.HTTP_200_OK, response.status_code)
        self.update_1.refresh_from_db()
        self._test_response_data(
            response,
            url=response.wsgi_request.build_absolute_uri(
                self.client.get_update_url(self.update_1.version)
            ),
            id=self.update_1.id,
            uuid=self.update_1.uuid,
            version=self.update_1.version,
            instrument_type="argos",
            version_expr=">2.0.0",
            description="test4",
            created_at=self.update_1.created_at,
            updated_at=self.update_1.updated_at,
            num_instruments_allocated=self._N_UPDATE_1_ALLOCATED_INSTRUMENTS,
        )

    def test_can_change_update(self):
        response = self.client.change_update(
            version=self.update_1.version,
            version_expr=">3.0.0",
        )
        self.assertEqual(status.HTTP_200_OK, response.status_code)
        self.update_1.refresh_from_db()
        self._test_response_data(
            response,
            url=response.wsgi_request.build_absolute_uri(
                self.client.get_update_url(self.update_1.version)
            ),
            id=self.update_1.id,
            uuid=self.update_1.uuid,
            version=self.update_1.version,
            instrument_type="argos",
            version_expr=">3.0.0",
            description="test1",
            created_at=self.update_1.created_at,
            updated_at=self.update_1.updated_at,
            num_instruments_allocated=self._N_UPDATE_1_ALLOCATED_INSTRUMENTS,
        )

    def test_can_delete_update(self):
        response = self.client.delete_update(self.update_1.version)
        self.assertEqual(status.HTTP_204_NO_CONTENT, response.status_code)
        self.assertFalse(Update.objects.filter(version=self.update_1.version).exists())

    def test_invalid_version_expr_return_bad_request(self):
        response = self.client.create_update(
            version="v3.0.0",
            instrument_type="argos",
            version_expr="invalid",
            description="test2",
        )
        self.assertEqual(status.HTTP_400_BAD_REQUEST, response.status_code)
        self.assertEqual(
            "invalid_semver_expression", response.data["version_expr"][0]["code"]
        )
