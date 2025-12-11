import typing

from rest_framework import status
from rest_framework.reverse import reverse
from rest_framework.test import APIClient, APITestCase

from accounts.tests.factory import DistributorUserFactory
from measuring.tests.factory import MeasuringInstrumentFactory
from system.models import Patch
from utils.tests import APIClientUploadFileMixin, AuthAPIClientMixin


class PatchAPIClientMixin(APIClientUploadFileMixin):
    """
    API client functionality for measuring app
    """

    get: typing.Callable
    put: typing.Callable
    patch: typing.Callable
    post: typing.Callable
    delete: typing.Callable

    @staticmethod
    def get_patches_url():
        return reverse("v1:system:patch-list")

    @staticmethod
    def get_patch_url(pk):
        return reverse("v1:system:patch-detail", kwargs={"pk": pk})

    def get_patches(self):
        url = self.get_patches_url()
        return self.get(url)

    def get_patch(self, pk):
        url = self.get_patch_url(pk)
        return self.get(url)

    def create_patch(self, **kwargs):
        url = self.get_patches_url()
        return self.post(url, data=kwargs, format="json")

    def update_patch(self, pk, **kwargs):
        url = self.get_patch_url(pk)
        return self.put(url, data=kwargs, format="json")

    def change_patch(self, pk, **kwargs):
        url = self.get_patch_url(pk)
        return self.patch(url, data=kwargs, format="json")

    def delete_patch(self, pk):
        url = self.get_patch_url(pk)
        return self.delete(url, format="json")


class PatchAPIClient(AuthAPIClientMixin, PatchAPIClientMixin, APIClient):
    """
    API client for patch model
    """


class PatchSuperuserAPITests(APITestCase):
    """
    Test suite for `system.Patch` API endpoints called from a superuser
    """

    client_class = PatchAPIClient
    _N_PATCH_1_ALLOCATED_INSTRUMENTS = 3

    def setUp(self) -> None:
        self.superuser = DistributorUserFactory(is_superuser=True)
        self.patch_1 = Patch.objects.create(
            level=1, instrument_type="argos", version_expr=">0.1.0", description="test1"
        )
        self.patch_2 = Patch.objects.create(
            level=1,
            instrument_type="airgreen",
            version_expr=">0.0.0",
            description="test2",
        )
        # Allocate patch 1 to three measuring instrument
        self.measuring_instruments = MeasuringInstrumentFactory.create_batch(
            size=self._N_PATCH_1_ALLOCATED_INSTRUMENTS,
            version="1.0.0",
            instrument_type="argos",
            set_up_provision=True,
        )
        self.measuring_instrument_patches = [
            self.patch_1.allocate_for_instrument(measuring_instrument)
            for measuring_instrument in self.measuring_instruments
        ]
        # Confirm that the first patch has been applied to the allocated
        # measuring instrument
        self.measuring_instrument_patches[0].confirm()
        self.client.force_authenticate(self.superuser)

    def _test_response_data(self, response, **kwargs):
        for key, value in kwargs.items():
            if key in ["created_at", "updated_at"]:
                value = value.isoformat().replace("+00:00", "Z")
            elif key == "uuid":
                value = str(value)
            self.assertEqual(value, response.data.pop(key))
        self.assertEqual({}, response.data)

    def test_can_list_patches(self):
        response = self.client.get_patches()
        self.assertEqual(status.HTTP_200_OK, response.status_code)
        self.assertEqual(len(response.data), 2)

    def test_can_get_patch(self):
        response = self.client.get_patch(self.patch_1.id)
        self.assertEqual(status.HTTP_200_OK, response.status_code)
        self._test_response_data(
            response,
            url=response.wsgi_request.build_absolute_uri(
                self.client.get_patch_url(self.patch_1.id)
            ),
            id=self.patch_1.id,
            uuid=self.patch_1.uuid,
            level=1,
            instrument_type="argos",
            version_expr=">0.1.0",
            description="test1",
            created_at=self.patch_1.created_at,
            updated_at=self.patch_1.updated_at,
            file=None,
            num_instruments_allocated=self._N_PATCH_1_ALLOCATED_INSTRUMENTS,
            num_instruments_applied=1,
        )

    def test_can_create_patch(self):
        response = self.client.create_patch(
            level=2,
            instrument_type="argos",
            version_expr=">=1.0.0",
            description="test2",
        )
        self.assertEqual(status.HTTP_201_CREATED, response.status_code, response.data)
        patch = Patch.objects.get(instrument_type="argos", level=2)
        self._test_response_data(
            response,
            url=response.wsgi_request.build_absolute_uri(
                self.client.get_patch_url(patch.id)
            ),
            id=patch.id,
            uuid=patch.uuid,
            level=2,
            instrument_type="argos",
            version_expr=">=1.0.0",
            description="test2",
            created_at=patch.created_at,
            updated_at=patch.updated_at,
            file=None,
        )

    def test_can_update_patch(self):
        response = self.client.update_patch(
            pk=self.patch_1.pk,
            level=1,
            instrument_type="argos",
            version_expr=">2.0.0",
            description="test4",
        )
        self.assertEqual(status.HTTP_200_OK, response.status_code)
        self.patch_1.refresh_from_db()
        self._test_response_data(
            response,
            url=response.wsgi_request.build_absolute_uri(
                self.client.get_patch_url(self.patch_1.id)
            ),
            id=self.patch_1.id,
            uuid=self.patch_1.uuid,
            level=1,
            instrument_type="argos",
            version_expr=">2.0.0",
            description="test4",
            created_at=self.patch_1.created_at,
            updated_at=self.patch_1.updated_at,
            file=None,
            num_instruments_allocated=self._N_PATCH_1_ALLOCATED_INSTRUMENTS,
            num_instruments_applied=1,
        )

    def test_can_change_patch(self):
        response = self.client.change_patch(
            pk=self.patch_1.pk,
            version_expr=">3.0.0",
        )
        self.assertEqual(status.HTTP_200_OK, response.status_code)
        self.patch_1.refresh_from_db()
        self._test_response_data(
            response,
            url=response.wsgi_request.build_absolute_uri(
                self.client.get_patch_url(self.patch_1.id)
            ),
            id=self.patch_1.id,
            uuid=self.patch_1.uuid,
            level=1,
            instrument_type="argos",
            version_expr=">3.0.0",
            description="test1",
            created_at=self.patch_1.created_at,
            updated_at=self.patch_1.updated_at,
            file=None,
            num_instruments_allocated=self._N_PATCH_1_ALLOCATED_INSTRUMENTS,
            num_instruments_applied=1,
        )

    def test_can_delete_patch(self):
        response = self.client.delete_patch(self.patch_1.pk)
        self.assertEqual(status.HTTP_204_NO_CONTENT, response.status_code)
        self.assertFalse(Patch.objects.filter(id=self.patch_1.pk).exists())

    def test_invalid_version_expr_return_bad_request(self):
        response = self.client.create_patch(
            level=2,
            instrument_type="argos",
            version_expr="invalid",
            description="test2",
        )
        self.assertEqual(status.HTTP_400_BAD_REQUEST, response.status_code)
        self.assertEqual(
            "invalid_semver_expression", response.data["version_expr"][0]["code"]
        )


class PatchUserAPITests(APITestCase):
    """
    Test suite for `system.Patch` API endpoints called from a user
    """

    client_class = PatchAPIClient

    def setUp(self) -> None:
        self.user = DistributorUserFactory(is_superuser=False)
        self.client.force_authenticate(self.user)

    def test_can_not_list_patches(self):
        response = self.client.get_patches()
        self.assertEqual(status.HTTP_403_FORBIDDEN, response.status_code)

    def test_can_not_get_patch(self):
        response = self.client.get_patch(1)
        self.assertEqual(status.HTTP_403_FORBIDDEN, response.status_code)

    def test_can_not_create_patch(self):
        response = self.client.create_patch(
            level=1,
            instrument_type="argos",
            version_expr=">=1.0.0",
            description="test2",
        )
        self.assertEqual(status.HTTP_403_FORBIDDEN, response.status_code)

    def test_can_not_update_patch(self):
        response = self.client.update_patch(
            pk=1,
            level=1,
            instrument_type="argos",
            version_expr=">2.0.0",
            description="test4",
        )
        self.assertEqual(status.HTTP_403_FORBIDDEN, response.status_code)

    def test_can_not_change_patch(self):
        response = self.client.change_patch(
            pk=1,
            version_expr=">3.0.0",
        )
        self.assertEqual(status.HTTP_403_FORBIDDEN, response.status_code)

    def test_can_not_delete_patch(self):
        response = self.client.delete_patch(1)
        self.assertEqual(status.HTTP_403_FORBIDDEN, response.status_code)
