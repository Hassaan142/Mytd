# -*- coding: utf-8 -*-
import datetime
from io import BytesIO

import pytz
from django.contrib.auth import get_user_model
from django.contrib.gis.geos import Point
from django.core.files import File
from django.core.files.base import ContentFile
from PIL import Image
from rest_framework import status
from rest_framework.reverse import reverse
from rest_framework.test import APIClient

from accounts.tests.factory import CustomerUserFactory, DistributorUserFactory
from organizations.models import Customer, Distributor, Organization
from organizations.tests.views import OrganizationsAPITests
from organizations.tests.views.test_customer_views import CustomersAPIClientMixin
from organizations.tests.views.test_distributor_views import DistributorsAPIClientMixin
from utils.tests import APIClientUploadFileMixin, APITestCase, AuthAPIClientMixin


class OrganizationsAPIClient(
    AuthAPIClientMixin,
    CustomersAPIClientMixin,
    DistributorsAPIClientMixin,
    APIClient,
    APIClientUploadFileMixin,
):
    """
    API client for organizations endpoint
    """

    def upload_organization_logo(self, pk, f, role, content_type="image/jpeg"):
        url = reverse(f"v1:organizations:{role}-upload-logo", kwargs={"pk": pk})
        return self.put_file(url, f, content_type=content_type)

    def remove_organization_logo(self, pk, role):
        url = reverse(f"v1:organizations:{role}-remove-logo", kwargs={"pk": pk})
        return self.delete(url)

    def get_organizations(self):
        url = reverse("v1:organizations:organization-list")
        return self.get(url)


class OrganizationsSpecialCasesAPITests(OrganizationsAPITests):
    """Test customers / distributors endpoint special cases"""

    client_class = OrganizationsAPIClient

    def setUp(self) -> None:
        # create distributors
        self.distributor_dc = Distributor.objects.create(
            name="DataCollect", master_data_id=""
        )

        # create customers for distributors
        self.dc_customer = Customer.objects.create(
            name="DC Customer",
            parent_distributor=self.distributor_dc,
            master_data_id="ABC98765",
        )

        self.dc_user = get_user_model().objects.create_user(
            "sales@datacollect.com", "sales", organization=self.distributor_dc
        )

    def test_can_list_all_organization_if_caller_is_superuser(self):
        """
        Test that superuser can list all organizations
        """
        count = Organization.objects.count()
        superuser = DistributorUserFactory(is_superuser=True)
        CustomerUserFactory(organization__parent_distributor=superuser.organization)
        self.client.force_authenticate(superuser)
        response = self.client.get_organizations()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data), count + 2)

    def test_cannot_list_all_organization_if_caller_is_not_superuser(self):
        """
        Test that normal user cannot list all organizations
        """
        user = DistributorUserFactory()
        CustomerUserFactory(organization__parent_distributor=user.organization)
        self.client.force_authenticate(user)
        response = self.client.get_organizations()
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_can_create_customer_if_master_data_id_for_parent_distributor_exists(
        self,
    ):
        """
        Test that creating a customer with a master data id that already exists for
        one of his customers is not possible
        """
        self.client.force_authenticate(self.dc_user)
        response = self.client.create_customer(
            master_data_id=self.dc_customer.master_data_id,
            name="New Customer",
            timezone="Europe/Berlin",
            period_of_validity_start="2023-09-23T00:00:00Z",
            period_of_validity_end="2023-09-30T00:00:00Z",
            confirm_period_validity_change=True,
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def test_can_change_customer_master_data_id(self):
        """
        Test that the `master_data_id` can be changed
        """
        self.client.force_authenticate(self.dc_user)
        response = self.client.change_customer(
            self.dc_customer.id,
            master_data_id="ERP12345",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            Customer.objects.filter(
                id=self.dc_customer.id, master_data_id="ERP12345"
            ).exists(),
            response.data,
        )

    def test_can_change_customer_nested_address(self):
        """
        Test that changing the nested address is possible
        """
        self.client.force_authenticate(self.dc_user)
        response = self.client.change_customer(
            self.dc_customer.id,
            address={
                "street": "New Street 1",
                "postal_code": "12345",
                "city": "New City",
                "region": "New Region",
                "country_code": "DE",
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            Customer.objects.filter(
                id=self.dc_customer.id,
                address_street="New Street 1",
                address_postal_code="12345",
                address_city="New City",
                address_region="New Region",
                address_country_code="DE",
            ).exists()
        )

    def test_can_change_customer_nested_coordinates(self):
        """
        Test that changing the nested coordinates is possible
        """
        self.client.force_authenticate(self.dc_user)
        response = self.client.change_customer(
            self.dc_customer.id,
            coordinates={
                "longitude": 9.976219,
                "latitude": 53.563400,
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            Customer.objects.filter(
                id=self.dc_customer.id,
                coordinates=Point(x=9.976219, y=53.563400, srid=4326),
            ).exists()
        )

    def test_response_includes_n_users(self):
        """
        Test that `n_users` is always set correctly in response
        """
        base_count = self.distributor_dc.users.count()
        n_expected = 5
        # generate `n_expected` objects
        CustomerUserFactory.create_batch(
            n_expected - base_count, organization=self.distributor_dc
        )
        self.client.force_authenticate(self.dc_user)
        response = self.client.get_distributor(self.distributor_dc.id)
        self.assertEqual(response.data["n_users"], n_expected)

    def test_parent_distributor_is_set_to_current_organization(self):
        """
        Test that the parent distributor is automatically set to the caller's
        organization if the parent distributor is not explicitly provided
        """
        self.client.force_authenticate(self.dc_user)
        self.client.create_customer(
            master_data_id="ERP12345",
            name="New Customer",
            timezone="Europe/Berlin",
            period_of_validity_start="2023-09-23T00:00:00Z",
            period_of_validity_end="2023-09-30T00:00:00Z",
            confirm_period_validity_change=True,
        )
        self.assertTrue(
            Customer.objects.filter(
                parent_distributor=self.distributor_dc,
                master_data_id="ERP12345",
                name="New Customer",
                timezone="Europe/Berlin",
                period_of_validity_start=datetime.datetime(
                    2023, 9, 23, tzinfo=pytz.utc
                ),
                period_of_validity_end=datetime.datetime(2023, 9, 30, tzinfo=pytz.utc),
            ).exists()
        )

    def test_response_includes_max_active_users(self):
        """
        Test that the max users setting is always set correctly in response
        """
        self.client.force_authenticate(self.dc_user)
        self.dc_user.organization.max_active_users = 5
        self.dc_user.organization.save(update_fields=["max_active_users"])
        response = self.client.get_distributor(self.distributor_dc.id)
        self.assertIn("max_active_users", response.data)
        self.assertEqual(response.data["max_active_users"], 5)

    def test_can_change_max_active_users_if_caller_is_superuser(self):
        """
        Test that the max users setting can be changed by superusers
        """
        user = DistributorUserFactory(
            is_superuser=True, organization=self.distributor_dc
        )
        self.client.force_authenticate(user)
        response = self.client.change_distributor(
            self.distributor_dc.id, max_active_users=100
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.distributor_dc.refresh_from_db()
        self.assertEqual(self.distributor_dc.max_active_users, 100)

    def test_can_change_max_active_users_if_caller_is_organization_admin(self):
        """
        Test that the max users setting can not be changed by non superusers
        """
        self.client.force_authenticate(self.dc_user)
        response = self.client.change_distributor(
            self.distributor_dc.id, max_active_users=100
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.distributor_dc.refresh_from_db()
        self.assertEqual(self.distributor_dc.max_active_users, 100)

    def test_organization_admin_user_is_not_required_if_organization_has_no_users(self):
        """
        Test that setting the organization admin user is not required when no
        users exist within the organization.
        """
        superuser = DistributorUserFactory(
            is_superuser=True, organization=self.distributor_dc
        )
        self.client.force_authenticate(superuser)
        response = self.client.update_customer(
            self.dc_customer.id,
            name="test",
            timezone="Europe/Berlin",
            master_data_id=self.dc_customer.master_data_id,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_organization_admin_user_is_required_if_organization_has_users(self):
        """
        Test that setting the organization admin user is required
        when users exist within the organization.
        """
        superuser = DistributorUserFactory(
            is_superuser=True, organization=self.distributor_dc
        )
        CustomerUserFactory(organization=self.dc_customer)
        self.client.force_authenticate(superuser)
        response = self.client.update_customer(
            self.dc_customer.id,
            name="test",
            timezone="Europe/Berlin",
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(
            response.data["organization_admin_user"][0]["code"], "required"
        )

    def test_can_not_set_organization_admin_user_to_user_from_a_different_organization(
        self,
    ):
        """
        Test that it is impossible to set the organization admin user to a user
        who is not part of the organization to be changed.
        """
        foreign_user = CustomerUserFactory()
        self.client.force_authenticate(self.dc_user)
        response = self.client.change_customer(
            self.dc_customer.id,
            organization_admin_user=reverse(
                "v1:accounts:user-detail", kwargs={"pk": foreign_user.pk}
            ),
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(
            response.data["organization_admin_user"][0]["code"], "does_not_exist"
        )


class OrganizationLogoAPITests(APITestCase):
    client_class = OrganizationsAPIClient

    def setUp(self) -> None:
        organization_logo = Image.new("RGB", size=(50, 50))
        self.organization_logo_x_img_f = BytesIO()
        organization_logo.save(self.organization_logo_x_img_f, "JPEG")
        self.organization_logo_x_img_f.seek(0)

    def test_can_upload_another_organization_logo_if_superuser(self):
        """
        Test superuser uploading a logo for another organization
        """

        customer_user = CustomerUserFactory.create(is_active=True)
        distributor_user = DistributorUserFactory(is_superuser=True)

        self.client.force_authenticate(distributor_user)

        response = self.client.upload_organization_logo(
            customer_user.organization.pk,
            File(self.organization_logo_x_img_f, name="organization_logo.jpg"),
            "customer",
        )
        self.assertEqual(
            response.status_code, status.HTTP_204_NO_CONTENT, response.data
        )
        customer_user.refresh_from_db()
        self.assertEqual(
            self.organization_logo_x_img_f.getvalue(),
            customer_user.organization.logo.read(),
        )

    def test_can_remove_another_organization_logo_if_superuser(self):
        """
        Test superuser removing a logo for another organization
        """
        customer_user = CustomerUserFactory.create(is_active=True)
        self.client.force_authenticate(customer_user)

        customer_user.organization.logo.save(
            "organization_logo.jpg",
            ContentFile(
                self.organization_logo_x_img_f.getvalue(), "organization_logo.jpg"
            ),
        )
        customer_user.refresh_from_db()
        self.assertEqual(
            self.organization_logo_x_img_f.getvalue(),
            customer_user.organization.logo.read(),
        )

        response = self.client.remove_organization_logo(
            customer_user.organization.pk, "customer"
        )
        self.assertEqual(
            response.status_code, status.HTTP_204_NO_CONTENT, response.data
        )
        customer_user.refresh_from_db()
        self.assertFalse(customer_user.organization.logo)

    def test_can_upload_organization_logo_if_admin(self):
        """
        Test admin uploading a logo for organization
        """

        customer_user = CustomerUserFactory.create(is_active=True)
        self.client.force_authenticate(customer_user)

        response = self.client.upload_organization_logo(
            customer_user.organization.pk,
            File(self.organization_logo_x_img_f, name="organization_logo.jpg"),
            "customer",
        )
        self.assertEqual(
            response.status_code, status.HTTP_204_NO_CONTENT, response.data
        )
        customer_user.refresh_from_db()
        self.assertEqual(
            self.organization_logo_x_img_f.getvalue(),
            customer_user.organization.logo.read(),
        )

    def test_can_remove_organization_logo_if_admin(self):
        """
        Test admin removing a logo for organization
        """
        customer_user = CustomerUserFactory.create(is_active=True)
        distributor_user = DistributorUserFactory(is_superuser=True)
        self.client.force_authenticate(distributor_user)

        customer_user.organization.logo.save(
            "organization_logo.jpg",
            ContentFile(
                self.organization_logo_x_img_f.getvalue(), "organization_logo.jpg"
            ),
        )
        customer_user.refresh_from_db()
        self.assertEqual(
            self.organization_logo_x_img_f.getvalue(),
            customer_user.organization.logo.read(),
        )

        response = self.client.remove_organization_logo(
            customer_user.organization.pk, "customer"
        )
        self.assertEqual(
            response.status_code, status.HTTP_204_NO_CONTENT, response.data
        )
        customer_user.refresh_from_db()
        self.assertFalse(customer_user.organization.logo)

    def test_distributor_cannot_upload_logo_of_another_organization(self):
        """
        Test non admin uploading a logo for organization
        """

        distributor_user = DistributorUserFactory.create(is_superuser=False)
        customer_user = CustomerUserFactory.create(
            organization__parent_distributor=distributor_user.organization
        )
        self.client.force_authenticate(distributor_user)
        response = self.client.upload_organization_logo(
            customer_user.organization.pk,
            File(self.organization_logo_x_img_f, name="organization_logo.jpg"),
            "customer",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_distributor_cannot_remove_logo_of_another_organization(self):
        """
        Test that a ds
        """
        distributor_user = DistributorUserFactory.create(is_superuser=False)
        customer_user = CustomerUserFactory.create(
            organization__parent_distributor=distributor_user.organization
        )

        customer_user.organization.logo.save(
            "organization_logo.jpg",
            ContentFile(
                self.organization_logo_x_img_f.getvalue(), "organization_logo.jpg"
            ),
        )
        customer_user.refresh_from_db()
        self.assertEqual(
            self.organization_logo_x_img_f.getvalue(),
            customer_user.organization.logo.read(),
        )

        self.client.force_authenticate(distributor_user)
        response = self.client.remove_organization_logo(
            customer_user.organization.pk, "customer"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)
        customer_user.refresh_from_db()
        self.assertTrue(customer_user.organization.logo)
