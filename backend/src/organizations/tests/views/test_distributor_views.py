# -*- coding: utf-8 -*-
import datetime
from collections import OrderedDict

import pytz
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.reverse import reverse
from rest_framework.test import APIClient
from unittest import mock

from utils.tests import AuthAPIClientMixin
from organizations.models import Distributor
from organizations.tests.factory import DistributorFactory
from organizations.tests.views import OrganizationsAPITests


class DistributorsAPIClientMixin(object):
    """
    API client functionality for distributors endpoint
    """

    def get_distributors(self):
        url = reverse("v1:organizations:distributor-list")
        return self.get(url)

    def get_distributor(self, pk):
        url = reverse("v1:organizations:distributor-detail", kwargs={"pk": pk})
        return self.get(url)

    def create_distributor(self, **kwargs):
        url = reverse("v1:organizations:distributor-list")
        return self.post(url, data=kwargs, format="json")

    def update_distributor(self, pk, **kwargs):
        url = reverse("v1:organizations:distributor-detail", kwargs={"pk": pk})
        return self.put(url, data=kwargs, format="json")

    def patch_distributor(self, pk, **kwargs):
        url = reverse("v1:organizations:distributor-detail", kwargs={"pk": pk})
        return self.patch(url, data=kwargs, format="json")

    def change_distributor(self, pk, **kwargs):
        url = reverse("v1:organizations:distributor-detail", kwargs={"pk": pk})
        return self.patch(url, data=kwargs, format="json")

    def delete_distributor(self, pk):
        url = reverse("v1:organizations:distributor-detail", kwargs={"pk": pk})
        return self.delete(url, format="json")


class DistributorsAPIClient(AuthAPIClientMixin, DistributorsAPIClientMixin, APIClient):
    """
    API client for distributors endpoint
    """


class DistributorsAPITests(OrganizationsAPITests):
    """Test distributors endpoint"""

    client_class = DistributorsAPIClient

    def setUp(self):
        # create distributors
        self.distributor_dc = Distributor.objects.create(
            name="DataCollect", master_data_id=""
        )
        self.distributor_x = Distributor.objects.create(name="Distributor X")

        # create users for customers and distributors
        self.dc_user_admin = get_user_model().objects.create_user(
            "admin@datacollect.com", "admin", organization=self.distributor_dc
        )
        self.dc_superuser = get_user_model().objects.create_superuser(
            "dev@datacollect.com", "datacollect", organization=self.distributor_dc
        )
        self.dc_user = get_user_model().objects.create_user(
            "sales@datacollect.com", "sales", organization=self.distributor_dc
        )


class DistributorsSimpleUserAPITests(DistributorsAPITests):
    """Test distributors endpoint when caller is a simple user"""

    def test_can_retrieve_own_organization_if_caller_is_simple_user(self):
        self.client.force_authenticate(self.dc_user)
        response = self.client.get_distributor(self.distributor_dc.id)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertDictEqual(
            response.data,
            self._get_organization_serialization(response, self.distributor_dc),
        )

    def test_can_not_retrieve_foreign_organization_if_caller_is_simple_user(self):
        self.client.force_authenticate(self.dc_user)
        response = self.client.get_distributor(self.distributor_x.id)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    def test_can_list_own_organization_if_caller_is_simple_user(self):
        DistributorFactory()  # ensure we have more than the user's own organization
        self.client.force_authenticate(self.dc_user)
        response = self.client.get_distributors()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["id"], self.dc_user.organization.id)

    def test_can_not_delete_if_caller_is_simple_user(self):
        self.client.force_authenticate(self.dc_user)
        response = self.client.delete_distributor(self.distributor_dc.id)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_can_not_change_if_caller_is_simple_user(self):
        self.client.force_authenticate(self.dc_user)
        response = self.client.change_distributor(self.distributor_dc.id)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_can_not_update_if_caller_is_simple_user(self):
        self.client.force_authenticate(self.dc_user)
        response = self.client.update_distributor(self.distributor_dc.id)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_can_not_create_if_caller_is_simple_user(self):
        self.client.force_authenticate(self.dc_user)
        response = self.client.create_distributor()
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_simple_user_cannot_update_organization_quota(self):
        self.client.force_authenticate(self.dc_user)
        response = self.client.patch_distributor(
            pk=self.dc_user.organization.id,
            max_quota=20,
            current_quota=6,
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class DistributorsOrganizationAdminUserAPITests(DistributorsAPITests):
    """Test distributors endpoint when caller is an organization admin user
    (and part of a distributor organization)"""

    def test_can_retrieve_own_organization_if_caller_is_admin_user(self):
        self.client.force_authenticate(self.dc_user_admin)
        response = self.client.get_distributor(self.distributor_dc.id)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertDictEqual(
            response.data,
            self._get_organization_serialization(response, self.distributor_dc),
        )

    def test_can_not_retrieve_foreign_organization_if_caller_is_admin_user(self):
        self.client.force_authenticate(self.dc_user_admin)
        response = self.client.get_distributor(self.distributor_x.id)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    @mock.patch("organizations.tasks.delete_organization.delay")
    def test_can_delete_own_organization_if_caller_is_admin_user(
        self, mock_organization_deletion
    ):
        self.client.force_authenticate(self.dc_user_admin)
        response = self.client.delete_distributor(self.distributor_dc.id)
        self.assertEqual(
            response.status_code, status.HTTP_204_NO_CONTENT, response.data
        )
        self.assertTrue(Distributor.objects.filter(id=self.distributor_dc.id).exists())
        self.assertTrue(
            Distributor.objects.get(id=self.distributor_dc.id).is_being_deleted
        )
        self.assertTrue(mock_organization_deletion.called)

    def test_can_not_delete_foreign_organization_if_caller_is_admin_user(self):
        self.client.force_authenticate(self.dc_user_admin)
        response = self.client.delete_distributor(self.distributor_x.id)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    def test_can_change_own_organization_if_caller_is_admin_user(self):
        self.client.force_authenticate(self.dc_user_admin)
        response = self.client.change_distributor(
            self.distributor_dc.id,
            name="New name",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            Distributor.objects.filter(
                id=self.distributor_dc.id,
                name="New name",
            ).exists()
        )

    def test_can_not_change_foreign_organization_if_caller_is_admin_user(self):
        self.client.force_authenticate(self.dc_user_admin)
        response = self.client.change_distributor(
            self.distributor_x.id,
            name="New name",
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    def test_can_list_own_organization_if_caller_is_admin_user(self):
        DistributorFactory()  # ensure we have more than the user's own organization
        self.client.force_authenticate(self.dc_user_admin)
        response = self.client.get_distributors()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["id"], self.dc_user_admin.organization.id)

    def test_can_not_update_if_caller_is_admin_user(self):
        self.client.force_authenticate(self.dc_user_admin)
        response = self.client.update_distributor(self.distributor_dc.id)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_can_not_create_if_caller_is_admin_user(self):
        self.client.force_authenticate(self.dc_user_admin)
        response = self.client.create_distributor()
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_admin_user_cannot_update_own_organization_quota(self):
        self.client.force_authenticate(self.dc_user_admin)
        self.client.patch_distributor(
            pk=self.dc_user_admin.organization.id,
            max_quota=20,
            current_quota=6,
        )
        quota_before_refresh = self.dc_user_admin.organization.current_quota
        self.dc_user_admin.organization.refresh_from_db()
        self.assertEqual(
            self.dc_user_admin.organization.current_quota, quota_before_refresh
        )


class DistributorsSuperUserAPITests(DistributorsAPITests):
    """Test distributors endpoint when caller is an super user"""

    def test_can_list_all_distributors_if_caller_is_superuser(self):
        """
        Test that a super user can list all distributors
        """
        self.client.force_authenticate(self.dc_superuser)
        response = self.client.get_distributors()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            [dict(d) for d in response.data],
            [
                self._get_organization_serialization(response, distributor)
                for distributor in Distributor.objects.all().order_by("id")
            ],
        )

    def test_can_retrieve_distributor_if_caller_is_superuser(self):
        self.client.force_authenticate(self.dc_superuser)
        response = self.client.get_distributor(self.distributor_x.id)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertDictEqual(
            response.data,
            self._get_organization_serialization(response, self.distributor_x),
        )

    @mock.patch("organizations.tasks.delete_organization.delay")
    def test_can_delete_distributor_if_caller_is_superuser(
        self, mock_organization_deletion
    ):
        # Delete users before to avoid `ProtectionError`.
        # A safe deletion should be handled in a separate test case.
        self.distributor_x.users.all().delete()

        self.client.force_authenticate(self.dc_superuser)
        response = self.client.delete_distributor(self.distributor_x.id)
        self.assertEqual(
            response.status_code, status.HTTP_204_NO_CONTENT, response.data
        )
        self.assertTrue(Distributor.objects.filter(id=self.distributor_x.id).exists())
        self.assertTrue(
            Distributor.objects.get(id=self.distributor_x.id).is_being_deleted
        )
        self.assertTrue(mock_organization_deletion.called)

    def test_can_change_distributor_if_caller_is_superuser(self):
        self.client.force_authenticate(self.dc_superuser)
        response = self.client.change_distributor(
            self.distributor_x.id,
            coordinates={
                "longitude": 9.976219,
                "latitude": 53.563400,
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertDictEqual(
            response.data,
            self._get_organization_serialization(
                response,
                self.distributor_x,
                coordinates=OrderedDict(
                    (
                        ("longitude", 9.976219),
                        ("latitude", 53.563400),
                    )
                ),
            ),
        )

    def test_can_update_distributor_if_caller_is_superuser(self):
        self.client.force_authenticate(self.dc_superuser)
        response = self.client.update_distributor(
            self.distributor_x.id, name="New name", timezone="Europe/Berlin"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            Distributor.objects.filter(
                id=self.distributor_x.id, name="New name", timezone="Europe/Berlin"
            ).exists(),
            response.data,
        )

    def test_can_create_distributor_if_caller_is_superuser(self):
        self.client.force_authenticate(self.dc_superuser)
        response = self.client.create_distributor(
            master_data_id="ERP12345",
            name="New Customer",
            timezone="Europe/Berlin",
            period_of_validity_start="2023-09-23T00:00:00Z",
            period_of_validity_end="2023-09-30T00:00:00Z",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(
            Distributor.objects.filter(
                master_data_id="ERP12345",
                name="New Customer",
                timezone="Europe/Berlin",
                period_of_validity_start=datetime.datetime(
                    2023, 9, 23, tzinfo=pytz.utc
                ),
                period_of_validity_end=datetime.datetime(2023, 9, 30, tzinfo=pytz.utc),
            ).exists()
        )

    def test_superuser_can_change_organization_quota(self):
        self.client.force_authenticate(self.dc_superuser)
        response = self.client.patch_distributor(
            pk=self.distributor_dc.id,
            max_quota=20,
            current_quota=6,
        )
        self.distributor_dc.refresh_from_db()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(self.distributor_dc.current_quota, 6)
        self.assertEqual(self.distributor_dc.max_quota, 20)
