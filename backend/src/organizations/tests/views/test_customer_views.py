# -*- coding: utf-8 -*-
import datetime
from collections import OrderedDict
from unittest import mock

import pytz
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from rest_framework import status
from rest_framework.reverse import reverse
from rest_framework.test import APIClient

from organizations.models import Customer, Distributor
from organizations.tests.factory import CustomerFactory
from organizations.tests.views import OrganizationsAPITests
from utils.tests import AuthAPIClientMixin


class CustomersAPIClientMixin(object):
    """
    API client functionality for distributors endpoint
    """

    def get_customers(self, distributor_id=None):
        url = reverse("v1:organizations:customer-list")
        params = {}
        if distributor_id:
            params["parent_distributor"] = distributor_id
        return self.get(url, params)

    def get_customer(self, pk):
        url = reverse("v1:organizations:customer-detail", kwargs={"pk": pk})
        return self.get(url)

    def create_customer(self, **kwargs):
        url = reverse("v1:organizations:customer-list")
        return self.post(url, data=kwargs, format="json")

    def update_customer(self, pk, **kwargs):
        url = reverse("v1:organizations:customer-detail", kwargs={"pk": pk})
        return self.put(url, data=kwargs, format="json")

    def patch_customer(self, pk, **kwargs):
        url = reverse("v1:organizations:customer-detail", kwargs={"pk": pk})
        return self.patch(url, data=kwargs, format="json")

    def change_customer(self, pk, **kwargs):
        url = reverse("v1:organizations:customer-detail", kwargs={"pk": pk})
        return self.patch(url, data=kwargs, format="json")

    def delete_customer(self, pk):
        url = reverse("v1:organizations:customer-detail", kwargs={"pk": pk})
        return self.delete(url, format="json")


class CustomersAPIClient(AuthAPIClientMixin, CustomersAPIClientMixin, APIClient):
    """
    API client for distributors endpoint
    """


class CustomersAPITests(OrganizationsAPITests):
    """Test customers endpoint"""

    client_class = CustomersAPIClient

    def setUp(self) -> None:
        # create distributors
        self.distributor_dc = Distributor.objects.create(
            name="DataCollect", master_data_id=""
        )
        self.distributor_x = Distributor.objects.create(name="Distributor X")

        # create customers for distributors
        self.dc_customer = Customer.objects.create(
            name="DC Customer",
            parent_distributor=self.distributor_dc,
            master_data_id="ABC98765",
        )
        self.x_customer = Customer.objects.create(
            name="Other Customer",
            parent_distributor=self.distributor_x,
            master_data_id="ABC98767",
        )

        self.dc_superuser = get_user_model().objects.create_superuser(
            "dev@datacollect.com", "datacollect", organization=self.distributor_dc
        )
        self.dc_user = get_user_model().objects.create_user(
            "sales@datacollect.com", "sales", organization=self.distributor_dc
        )
        self.x_customer_admin_user = get_user_model().objects.create_user(
            "user@x-customer.com", "password", organization=self.x_customer
        )
        self.x_customer_user = get_user_model().objects.create_user(
            "user2@x-customer.com", "password", organization=self.x_customer
        )

    def _assertOneBillingEMailSent(self, subject):
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [settings.ACCOUNTS_BILLING_EMAIL])
        self.assertEqual(mail.outbox[0].subject, subject)

    def assertQuotaEMailAndPeriodOfValidityEMailSent(self):
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(mail.outbox[0].to, [settings.ACCOUNTS_BILLING_EMAIL])
        self.assertEqual(mail.outbox[1].to, [settings.ACCOUNTS_BILLING_EMAIL])
        self.assertEqual(
            set(m.subject for m in mail.outbox),
            {"Add quota hours", "Period of validity changed"},
        )

    def assertOnlyQuotaEMailSent(self):
        self._assertOneBillingEMailSent("Add quota hours")

    def assertOnlyPeriodOfValidityEMailSent(self):
        self._assertOneBillingEMailSent("Period of validity changed")

    def assertNoBillingEMailSent(self):
        self.assertEqual(len(mail.outbox), 0)


class CustomersSimpleUserAPITests(CustomersAPITests):
    """Test customers endpoint when caller is a simple user"""

    def test_can_retrieve_own_organization_if_caller_is_simple_user(self):
        self.client.force_authenticate(self.x_customer_user)
        response = self.client.get_customer(self.x_customer.id)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertDictEqual(
            response.data,
            self._get_organization_serialization(response, self.x_customer),
        )

    def test_can_not_retrieve_foreign_organization_if_caller_is_simple_user(self):
        self.client.force_authenticate(self.x_customer_user)
        response = self.client.get_customer(self.dc_customer.id)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    def test_not_list_own_organization_if_caller_is_simple_user(self):
        CustomerFactory()  # ensure we have more than the user's own organization
        self.client.force_authenticate(self.x_customer_user)
        response = self.client.get_customers()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["id"], self.x_customer_user.organization.id)

    def test_can_not_delete_if_caller_is_simple_user(self):
        self.client.force_authenticate(self.x_customer_user)
        response = self.client.delete_customer(self.x_customer.id)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_can_not_change_if_caller_is_simple_user(self):
        self.client.force_authenticate(self.x_customer_user)
        response = self.client.change_customer(self.x_customer.id)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_can_not_update_if_caller_is_simple_user(self):
        self.client.force_authenticate(self.x_customer_user)
        response = self.client.update_customer(self.x_customer.id)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_can_not_create_if_caller_is_simple_user(self):
        self.client.force_authenticate(self.x_customer_user)
        response = self.client.create_customer()
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_simple_user_cannot_update_organization_quota(self):
        self.client.force_authenticate(self.x_customer_user)
        response = self.client.patch_customer(
            pk=self.x_customer_user.organization.id,
            max_quota=20,
            current_quota=6,
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_simple_user_can_not_change_period_of_validity(self):
        self.client.force_authenticate(self.x_customer_user)
        response = self.client.update_customer(
            pk=self.x_customer_user.organization.id,
            name="test",
            timezone="Europe/Berlin",
            period_of_validity_start="2023-09-23T00:00:00Z",
            period_of_validity_end="2023-09-30T00:00:00Z",
            confirm_period_validity_change=True,
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class CustomersOrganizationAdminUserAPITests(CustomersAPITests):
    """Test customers endpoint when caller is an organization admin user"""

    def test_can_retrieve_own_organization_if_caller_is_admin_user(self):
        self.client.force_authenticate(self.x_customer_admin_user)
        response = self.client.get_customer(self.x_customer.id)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertDictEqual(
            response.data,
            self._get_organization_serialization(response, self.x_customer),
        )

    def test_can_not_retrieve_foreign_organization_if_caller_is_admin_user(self):
        self.client.force_authenticate(self.x_customer_admin_user)
        response = self.client.get_customer(self.dc_customer.id)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    @mock.patch("organizations.tasks.delete_organization.delay")
    def test_can_delete_own_organization_if_caller_is_admin_user(
        self, mock_organization_deletion
    ):
        self.client.force_authenticate(self.x_customer_admin_user)
        response = self.client.delete_customer(self.x_customer.id)
        self.assertEqual(
            response.status_code, status.HTTP_204_NO_CONTENT, response.data
        )
        self.assertTrue(Customer.objects.filter(id=self.x_customer.id).exists())
        self.assertTrue(Customer.objects.get(id=self.x_customer.id).is_being_deleted)
        self.assertTrue(mock_organization_deletion.called)

    def test_can_not_delete_foreign_organization_if_caller_is_admin_user(self):
        self.client.force_authenticate(self.x_customer_admin_user)
        response = self.client.delete_customer(self.dc_customer.id)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    def test_can_change_own_organization_if_caller_is_admin_user(self):
        self.client.force_authenticate(self.x_customer_admin_user)
        response = self.client.change_customer(
            self.x_customer.id,
            name="New name",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            Customer.objects.filter(
                id=self.x_customer.id,
                name="New name",
            ).exists()
        )
        self.assertNoBillingEMailSent()

    def test_can_not_change_foreign_organization_if_caller_is_admin_user(self):
        self.client.force_authenticate(self.x_customer_admin_user)
        response = self.client.change_customer(
            self.dc_customer.id,
            name="New name",
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    def test_can_list_own_organization_if_caller_is_admin_user(self):
        CustomerFactory()  # ensure we have more than the user's own organization
        self.client.force_authenticate(self.x_customer_admin_user)
        response = self.client.get_customers()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["id"], self.x_customer_admin_user.organization.id
        )

    def test_can_not_update_if_caller_is_admin_user(self):
        self.client.force_authenticate(self.x_customer_admin_user)
        response = self.client.update_customer(self.x_customer.id)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_can_not_create_if_caller_is_admin_user(self):
        self.client.force_authenticate(self.x_customer_admin_user)
        response = self.client.create_customer()
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_admin_user_cannot_update_organization_quota(self):
        self.client.force_authenticate(self.x_customer_admin_user)
        self.client.patch_customer(
            pk=self.x_customer_admin_user.organization.id,
            max_quota=20,
            current_quota=6,
        )

        quota_before_refresh = self.x_customer_admin_user.organization.current_quota
        self.x_customer_admin_user.organization.refresh_from_db()
        self.assertEqual(
            self.x_customer_admin_user.organization.current_quota, quota_before_refresh
        )

    def test_can_not_change_parent_distributor_if_is_orga_admin(self):
        self.client.force_authenticate(self.x_customer_admin_user)
        self.client.patch_customer(
            pk=self.x_customer_admin_user.organization.id,
            parent_distributor=self.x_customer_admin_user.organization.url,
        )

        self.x_customer_admin_user.organization.refresh_from_db()
        self.assertNotEqual(
            self.x_customer_admin_user.organization.parent_distributor,
            self.x_customer_admin_user.organization,
        )


class CustomersDistributorUserAPITests(CustomersAPITests):
    """Test customers endpoint when caller is a distributor user"""

    def test_can_only_list_own_customers_if_caller_is_distributor(self):
        # ensure we have a customer that does not belong to the callers organization
        CustomerFactory(parent_distributor=self.distributor_x)

        self.client.force_authenticate(self.dc_user)
        response = self.client.get_customers()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            response.data,
            [
                self._get_organization_serialization(response, customer)
                for customer in Customer.objects.filter(
                    parent_distributor=self.dc_user.organization
                )
            ],
        )

    def test_can_retrieve_own_customer_if_caller_is_distributor(self):
        self.client.force_authenticate(self.dc_user)
        response = self.client.get_customer(self.dc_customer.id)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertDictEqual(
            response.data,
            self._get_organization_serialization(response, self.dc_customer),
        )

    def test_can_not_retrieve_foreign_customer_if_caller_is_distributor(self):
        self.client.force_authenticate(self.dc_user)
        response = self.client.get_customer(self.x_customer.id)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    @mock.patch("organizations.tasks.delete_organization.delay")
    def test_can_delete_own_customer_if_caller_is_distributor(
        self, mock_organization_deletion
    ):
        self.client.force_authenticate(self.dc_user)
        response = self.client.delete_customer(self.dc_customer.id)
        self.assertEqual(
            response.status_code, status.HTTP_204_NO_CONTENT, response.data
        )
        self.assertTrue(Customer.objects.filter(id=self.dc_customer.id).exists())
        self.assertTrue(Customer.objects.get(id=self.dc_customer.id).is_being_deleted)
        self.assertTrue(mock_organization_deletion.called)

    def test_can_not_delete_foreign_customer_if_caller_is_distributor(self):
        self.client.force_authenticate(self.dc_user)
        response = self.client.delete_customer(self.x_customer.id)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    def test_can_change_own_customer_if_caller_is_distributor(self):
        self.client.force_authenticate(self.dc_user)
        response = self.client.change_customer(
            self.dc_customer.id,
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
                self.dc_customer,
                coordinates=OrderedDict(
                    (
                        ("longitude", 9.976219),
                        ("latitude", 53.563400),
                    )
                ),
            ),
        )
        self.assertNoBillingEMailSent()

    def test_can_not_change_foreign_customer_if_caller_is_distributor(self):
        self.client.force_authenticate(self.dc_user)
        response = self.client.change_customer(self.x_customer.id)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    def test_can_not_update_if_caller_is_distributor(self):
        self.client.force_authenticate(self.dc_user)
        response = self.client.update_customer(
            self.x_customer.id,
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_can_create_own_customer_if_caller_is_distributor(self):
        self.client.force_authenticate(self.dc_user)
        response = self.client.create_customer(
            parent_distributor=self.distributor_dc.url,
            master_data_id="ERP12345",
            name="New Customer",
            timezone="Europe/Berlin",
            period_of_validity_start="2023-09-23T00:00:00Z",
            period_of_validity_end="2023-09-30T00:00:00Z",
            confirm_period_validity_change=True,
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(
            Customer.objects.filter(
                parent_distributor_id=self.distributor_dc.id,
                master_data_id="ERP12345",
                name="New Customer",
                timezone="Europe/Berlin",
                period_of_validity_start=datetime.datetime(
                    2023, 9, 23, tzinfo=pytz.utc
                ),
                period_of_validity_end=datetime.datetime(2023, 9, 30, tzinfo=pytz.utc),
            ).exists()
        )
        self.assertOnlyPeriodOfValidityEMailSent()

    def test_create_own_customer_if_is_distributor_quota_billing_mail_is_sent(
        self,
    ):
        """test_can_create_own_customer_if_is_
        distributor_and_quota_billing_mail_is_sent"""

        self.client.force_authenticate(self.dc_user)
        response = self.client.create_customer(
            parent_distributor=self.distributor_dc.url,
            master_data_id="ERP12345",
            name="New Customer",
            timezone="Europe/Berlin",
            period_of_validity_start="2023-09-23T00:00:00Z",
            period_of_validity_end="2023-09-30T00:00:00Z",
            confirm_period_validity_change=True,
            max_quota=20,
            confirm_quota_charge=True,
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(
            Customer.objects.filter(
                parent_distributor_id=self.distributor_dc.id,
                master_data_id="ERP12345",
                name="New Customer",
                timezone="Europe/Berlin",
                period_of_validity_start=datetime.datetime(
                    2023, 9, 23, tzinfo=pytz.utc
                ),
                period_of_validity_end=datetime.datetime(2023, 9, 30, tzinfo=pytz.utc),
                max_quota=20,
            ).exists()
        )
        self.assertQuotaEMailAndPeriodOfValidityEMailSent()

    def test_can_not_create_foreign_customer_if_caller_is_distributor(self):
        self.client.force_authenticate(self.dc_user)
        response = self.client.create_customer(
            parent_distributor=self.distributor_x.url,
            master_data_id="ERP12345",
            name="New Customer",
            timezone="Europe/Berlin",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_cannot_create_customer_distributor_no_validity_confirmed(self):
        """test_can_not_create_own_customer_if_caller_is_distributor_and_not_period_validity_change_confirmed"""
        self.client.force_authenticate(self.dc_user)
        response = self.client.create_customer(
            parent_distributor=self.distributor_dc.url,
            master_data_id="ERP12345",
            name="New Customer",
            timezone="Europe/Berlin",
            period_of_validity_start="2023-09-23T00:00:00Z",
            period_of_validity_end="2023-09-30T00:00:00Z",
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(
            response.data["confirm_period_validity_change"][0]["code"], "invalid"
        )

    def test_cannot_create_customer_distributor_no_validity_set(self):
        """test_can_not_create_own_customer_if_caller_is_distributor_and_period_of_validity_not_set"""
        self.client.force_authenticate(self.dc_user)
        response = self.client.create_customer(
            parent_distributor=self.distributor_dc.url,
            master_data_id="ERP12345",
            name="New Customer",
            timezone="Europe/Berlin",
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(
            response.data["period_of_validity_start"][0]["code"], "required"
        )
        self.assertEqual(response.data["period_of_validity_end"][0]["code"], "required")

    def test_cannot_create_customer_distributor_partial_validity_set(self):
        """test_can_not_create_own_customer_if_caller_is_distributor_and_period_of_validity_partially_set"""

        kwargs = dict(
            master_data_id="ERP12345",
            name="New Customer",
            timezone="Europe/Berlin",
        )
        self.client.force_authenticate(self.dc_user)

        # Test with `period_of_validity_start` set and `period_of_validity_end` omitted
        kwargs["period_of_validity_start"] = "2023-09-23T00:00:00Z"
        kwargs["period_of_validity_end"] = None
        response = self.client.create_customer(
            **kwargs,
            parent_distributor=self.distributor_dc.url,
            confirm_period_validity_change=True
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertFalse(
            Customer.objects.filter(
                parent_distributor_id=self.distributor_dc.id, **kwargs
            ).exists()
        )

        # Test with `period_of_validity_end` set and `period_of_validity_start` omitted
        kwargs["period_of_validity_start"] = None
        kwargs["period_of_validity_end"] = "2023-09-30T00:00:00Z"
        response = self.client.create_customer(
            **kwargs,
            parent_distributor=self.distributor_dc.url,
            confirm_period_validity_change=True
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(
            Customer.objects.filter(
                parent_distributor_id=self.distributor_dc.id, **kwargs
            ).exists()
        )

    def test_distributor_can_change_own_customer_quota(self):
        self.client.force_authenticate(self.dc_user)
        response = self.client.patch_customer(
            pk=self.dc_customer.id, max_quota=20, confirm_quota_charge=True
        )
        self.dc_customer.refresh_from_db()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(self.dc_customer.max_quota, 20)
        self.assertOnlyQuotaEMailSent()

    def test_cannot_change_own_customer_quota_if_not_confirmed(self):
        self.client.force_authenticate(self.dc_user)
        response = self.client.patch_customer(
            pk=self.dc_customer.id,
            max_quota=10,
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertIn("confirm_quota_charge", response.data)
        self.assertEqual(response.data["confirm_quota_charge"][0]["code"], "invalid")

    def test_distributor_cannot_change_foreign_customer_quota(self):
        self.client.force_authenticate(self.dc_user)
        response = self.client.patch_customer(
            pk=self.x_customer.id,
            max_quota=20,
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_distributor_cannot_decrease_quota(self):
        self.dc_customer.max_quota = 20
        self.dc_customer.save()

        self.client.force_authenticate(self.dc_user)
        response = self.client.patch_customer(
            pk=self.dc_customer.id,
            max_quota=18,
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertIn("max_quota", response.data)
        self.assertEqual(response.data["max_quota"][0]["code"], "invalid")

    def test_email_is_sent_when_a_distributor_changes_max_quota(self):
        self.client.force_authenticate(self.dc_user)
        response = self.client.patch_customer(
            pk=self.dc_customer.id, max_quota=20, confirm_quota_charge=True
        )
        self.dc_customer.refresh_from_db()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertOnlyQuotaEMailSent()

    def test_period_of_validity_start_can_not_be_greater_than_period_of_validity_end(
        self,
    ):
        self.client.force_authenticate(self.dc_user)
        response = self.client.create_customer(
            parent_distributor=self.distributor_dc.url,
            master_data_id="ERP12345",
            name="New Customer",
            timezone="Europe/Berlin",
            period_of_validity_start="2023-09-30T02:00:00Z",
            period_of_validity_end="2023-09-30T00:00:00Z",
            confirm_period_validity_change=True,
        )
        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        self.assertEqual(
            response.data["period_of_validity_start"][0]["code"], "exceeds_end_date"
        )


class CustomersSuperUserAPITests(CustomersAPITests):
    """Test customers endpoint when caller is a superuser"""

    def test_can_list_all_customers_if_caller_is_superuser(self):
        """
        Test that a superuser can list all customers
        """
        self.client.force_authenticate(self.dc_superuser)
        response = self.client.get_customers()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            [dict(d) for d in response.data],
            [
                self._get_organization_serialization(response, customer)
                for customer in Customer.objects.all().order_by("id")
            ],
        )

    def test_can_retrieve_customer_if_caller_is_superuser(self):
        self.client.force_authenticate(self.dc_superuser)
        response = self.client.get_customer(self.x_customer.id)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

        self.assertDictEqual(
            response.data,
            self._get_organization_serialization(response, self.x_customer),
        )

    @mock.patch("organizations.views.delete_organization.delay")
    def test_can_delete_customer_if_caller_is_superuser(self, mock_delete_organization):
        # Create customer without any users.
        # A safe deletion should be handled in a separate test case.
        customer = CustomerFactory()
        self.client.force_authenticate(self.dc_superuser)
        response = self.client.delete_customer(customer.id)
        self.assertEqual(
            response.status_code, status.HTTP_204_NO_CONTENT, response.data
        )
        customer.refresh_from_db()
        self.assertTrue(customer.is_being_deleted)
        mock_delete_organization.assert_called_with(customer.id)

    def test_can_change_customer_if_caller_is_superuser(self):
        self.client.force_authenticate(self.dc_superuser)
        response = self.client.change_customer(
            self.x_customer.id,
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
                self.x_customer,
                coordinates=OrderedDict(
                    (
                        ("longitude", 9.976219),
                        ("latitude", 53.563400),
                    )
                ),
            ),
        )
        self.assertNoBillingEMailSent()

    def test_can_update_customer_if_caller_is_superuser(self):
        self.client.force_authenticate(self.dc_superuser)
        from rest_framework.response import Response

        response: Response = self.client.update_customer(
            self.x_customer.id,
            parent_distributor=self.distributor_dc.url,
            name="New name",
            organization_admin_user=reverse(
                "v1:accounts:user-detail", kwargs={"pk": self.x_customer_user.pk}
            ),
            timezone="Europe/Berlin",
            master_data_id=self.x_customer.master_data_id,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(
            Customer.objects.filter(
                id=self.x_customer.id,
                parent_distributor_id=self.distributor_dc.id,
                name="New name",
                organization_admin_user_id=self.x_customer_user.id,
                timezone="Europe/Berlin",
            ).exists(),
            response.data,
        )
        self.assertNoBillingEMailSent()

    def test_can_create_customer_if_caller_is_superuser(self):
        self.client.force_authenticate(self.dc_superuser)
        response = self.client.create_customer(
            parent_distributor=self.distributor_x.url,
            master_data_id="ERP12345",
            name="New Customer",
            timezone="Europe/Berlin",
            period_of_validity_start="2023-09-23T00:00:00Z",
            period_of_validity_end="2023-09-30T00:00:00Z",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(
            Customer.objects.filter(
                parent_distributor_id=self.distributor_x.id,
                master_data_id="ERP12345",
                name="New Customer",
                timezone="Europe/Berlin",
                period_of_validity_start=datetime.datetime(
                    2023, 9, 23, tzinfo=pytz.utc
                ),
                period_of_validity_end=datetime.datetime(2023, 9, 30, tzinfo=pytz.utc),
            ).exists()
        )
        self.assertNoBillingEMailSent()

    def test_filter_cus_by_organization_if_cus_is_distributor_and_superuser(self):
        """
        Test that a superuser which is also a distributor can filter
        the customers by his/her own
        organization
        """
        # ensure we have customers of different parent distributors
        CustomerFactory.create_batch(size=1, parent_distributor=self.distributor_dc)
        CustomerFactory.create_batch(size=1, parent_distributor=self.distributor_x)

        self.client.force_authenticate(self.dc_superuser)
        response = self.client.get_customers(distributor_id=self.distributor_x.id)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data), self.distributor_x.customers.count())

    def test_superuser_can_change_organization_quota(self):
        self.client.force_authenticate(self.dc_superuser)
        response = self.client.patch_customer(
            pk=self.x_customer.id,
            max_quota=20,
            current_quota=6,
        )
        self.x_customer.refresh_from_db()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(self.x_customer.current_quota, 6)
        self.assertEqual(self.x_customer.max_quota, 20)
        self.assertNoBillingEMailSent()
