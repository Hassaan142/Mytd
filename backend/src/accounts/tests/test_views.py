# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from unittest import mock
from unittest.mock import patch, MagicMock, mock_open

import datetime

import pytz

from accounts.conf import settings as accounts_settings
from accounts.tests.factory import (
    CustomerUserFactory,
    DistributorUserFactory,
    USER_DEFAULT_PASSWORD,
)
from accounts.token_claims import JwtClaims
from accounts.utils import account_confirm_token_generator
from accounts.views import SystemInfoViewSet
from configurations.models import Configuration, ConfigurationSpeedInterval
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from organizations.tests.factory import CustomerFactory, DistributorFactory
from organizations.tests.views import get_organization_serialization
from rest_framework import status
from rest_framework.exceptions import ErrorDetail
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from organizations.utils import get_default_distributor
from utils.tests import APITestCase, AuthAPIClientMixin, APIClientUploadFileMixin


class AccountsAPIClientMixin(APIClientUploadFileMixin):
    """
    API client functionality for accounts app
    """

    def obtain_token(self, email, password=USER_DEFAULT_PASSWORD):
        url = reverse("v1:accounts:token-obtain-pair")
        return self.post(
            url, data={"email": email, "password": password}, format="json"
        )

    def token_for_user(self, user):
        url = reverse("v1:accounts:token-for-user")
        return self.post(url, data={"user": user}, format="json")

    def get_users(self, organization_id=None):
        url = reverse("v1:accounts:user-list")
        params = {}
        if organization_id:
            params["organization"] = organization_id
        return self.get(url, params)

    def get_user(self, pk):
        url = reverse("v1:accounts:user-detail", kwargs={"pk": pk})
        return self.get(url)

    def create_user(self, **kwargs):
        url = reverse("v1:accounts:user-list")
        return self.post(url, data=kwargs, format="json")

    def change_user(self, pk, **kwargs):
        url = reverse("v1:accounts:user-detail", kwargs={"pk": pk})
        return self.patch(url, data=kwargs, format="json")

    def delete_user(self, pk):
        url = reverse("v1:accounts:user-detail", kwargs={"pk": pk})
        return self.delete(url, format="json")

    def get_invitation_link(self, pk):
        url = reverse("v1:accounts:user-get-invitation-link", kwargs={"pk": pk})
        return self.get(url, format="json")

    def send_user_invitation_mail(self, pk):
        url = reverse("v1:accounts:user-send-invitation", kwargs={"pk": pk})
        return self.put(url, format="json")

    def send_user_password_reset_mail(self, email):
        url = reverse("v1:accounts:user-send-password-reset")
        return self.put(url, data={"email": email}, format="json")

    def get_user_confirm_data(self, uidb64, token):
        url = reverse(
            "v1:accounts:user-confirm", kwargs={"uidb64": uidb64, "token": token}
        )
        return self.get(url, format="json")

    def confirm_user(self, uidb64, token, email, password, **data):
        url = reverse(
            "v1:accounts:user-confirm", kwargs={"uidb64": uidb64, "token": token}
        )
        return self.post(
            url, data={"email": email, "password": password, **data}, format="json"
        )

    def reset_user_password(self, uidb64, token, password):
        url = reverse(
            "v1:accounts:user-reset-password", kwargs={"uidb64": uidb64, "token": token}
        )
        return self.post(url, data={"password": password}, format="json")

    def set_user_password(self, pk, password):
        url = reverse("v1:accounts:user-set-password", kwargs={"pk": pk})
        return self.post(url, data={"password": password}, format="json")

    def upload_organization_logo(self, pk, f, content_type="image/jpeg"):
        url = reverse("v1:accounts:user-upload-logo", kwargs={"pk": pk})
        return self.put_file(url, f, content_type=content_type)

    def remove_organization_logo(self, pk):
        url = reverse("v1:accounts:user-remove-logo", kwargs={"pk": pk})
        return self.delete(url)

    def get_backend_system_info(self):
        url = reverse("v1:accounts:system-info-get")
        return self.get(url)


class AccountsAPIClient(AuthAPIClientMixin, AccountsAPIClientMixin, APIClient):
    """
    API client for accounts app
    """


def _get_user_serialization(response, user, excludes=None):
    excludes = excludes or set()
    data = {
        "url": response.wsgi_request.build_absolute_uri(
            reverse("v1:accounts:user-detail", kwargs={"pk": user.id})
        ),
        "id": user.id,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "honorific_prefix": user.honorific_prefix,
        "honorific_suffix": user.honorific_suffix,
        "organization": get_organization_serialization(
            response,
            user.organization,
            excludes={
                "n_users",
                "n_instruments",
                "parent_distributor",
                "billing_rate_per_hour",
            },
        ),
        "date_created": (
            None
            if user.date_created is None
            else user.date_created.isoformat().replace("+00:00", "Z")
        ),
        "date_last_invitation_email_sent": (
            None
            if user.date_last_invitation_email_sent is None
            else user.date_last_invitation_email_sent.isoformat().replace("+00:00", "Z")
        ),
        "date_confirmed": (
            None
            if user.date_confirmed is None
            else user.date_confirmed.isoformat().replace("+00:00", "Z")
        ),
        "is_active": user.is_active,
        "links": {
            "get_invitation_link": response.wsgi_request.build_absolute_uri(
                reverse("v1:accounts:user-get-invitation-link", kwargs={"pk": user.id})
            ),
            "send_invitation": response.wsgi_request.build_absolute_uri(
                reverse("v1:accounts:user-send-invitation", kwargs={"pk": user.id})
            ),
        },
    }

    for exclude in excludes:
        exclude_obj = data
        *attrs, exclude_field = exclude.split("__")
        for attr in attrs:
            exclude_obj = exclude_obj[attr]

        del exclude_obj[exclude_field]

    return data


class AccountsAuthenticateAPITests(APITestCase):
    client_class = AccountsAPIClient

    def test_superuser_can_obtain_token_for_user(self):
        """
        Test that a superuser can obtain a token for a different user
        """
        superuser = DistributorUserFactory.create(is_superuser=True)
        foreign_customer_user = CustomerUserFactory()
        self.client.force_authenticate(superuser)
        response = self.client.token_for_user(
            reverse("v1:accounts:user-detail", kwargs={"pk": foreign_customer_user.id})
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        token = AccessToken(response.data["access"])
        self.assertEqual(token[JwtClaims.USER_ID.value], foreign_customer_user.id)

    def test_user_can_authenticate_when_active(self):
        """
        Test that an active user can authenticate.
        """
        user = CustomerUserFactory.create(
            is_active=True,
            organization__period_of_validity_start=datetime.datetime(
                2000, 1, 1, tzinfo=pytz.utc
            ),
        )
        response = self.client.obtain_token(user.email)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_user_can_not_authenticate_when_not_active(self):
        """
        Test that a user cannot authenticate when not active.
        """
        user = CustomerUserFactory.create(is_active=False)
        response = self.client.obtain_token(user.email)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual("no_active_account", response.data["code"])

    @mock.patch(
        "django.utils.timezone.now",
        return_value=datetime.datetime(2022, 3, 24, tzinfo=pytz.UTC),
    )
    def test_distributor_customer_user_can_authenticate_when_organization_inside_validity_period(
        self, timezone_now_mock
    ):
        """
        Test that a customer user, which has a parent distributor, can authenticate when the
        user's organization is inside the set validity period.
        """
        user = CustomerUserFactory.create(
            is_active=True,
            organization__period_of_validity_start=(
                timezone_now_mock() - datetime.timedelta(days=20)
            ),
        )
        response = self.client.obtain_token(user.email)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    @mock.patch(
        "django.utils.timezone.now",
        return_value=datetime.datetime(2022, 3, 24, hour=3, tzinfo=pytz.UTC),
    )
    def test_distributor_customer_user_can_not_authenticate_when_organization_is_not_valid(
        self, timezone_now_mock
    ):
        """
        Test that a customer user, which has a parent distributor, cannot authenticate when the organization validity
        period has been set.
        """
        user = CustomerUserFactory.create(
            is_active=True,
            organization__period_of_validity_start=(
                timezone_now_mock() - datetime.timedelta(days=20)
            ),
            organization__period_of_validity_end=(
                timezone_now_mock().replace(hour=0, minute=0, second=0, microsecond=0)
            ),
        )
        response = self.client.obtain_token(user.email)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(
            "distributor_managed_organization_deactivated", response.data["code"]
        )

    @mock.patch(
        "django.utils.timezone.now",
        return_value=datetime.datetime(2022, 3, 24, tzinfo=pytz.UTC),
    )
    def test_datacollect_customer_user_can_not_authenticate_when_organization_is_not_valid(
        self, timezone_now_mock
    ):
        """
        Test that a customer user, which has a DataCollect as a distributor,
        cannot authenticate when the organization validity period has been set.
        """
        user = CustomerUserFactory.create(
            is_active=True,
            organization__period_of_validity_start=(
                timezone_now_mock() + datetime.timedelta(days=1)
            ),
            organization__parent_distributor=get_default_distributor(),
        )
        response = self.client.obtain_token(user.email)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual("dc_managed_organization_deactivated", response.data["code"])


class AccountsGetUserApiTests(APITestCase):
    client_class = AccountsAPIClient

    def _test_get_user_data_succeeds(self, caller, user=None, response_excludes=None):
        self.maxDiff = None
        if user is None:
            user = caller
        self.client.force_authenticate(caller)
        response = self.client.get_user(user.id)
        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        self.assert_response_data_equal(
            _get_user_serialization(response, user, excludes=response_excludes),
            response.data,
        )

    def _test_get_own_user_data_succeeds(self, user):
        self._test_get_user_data_succeeds(
            user,
            response_excludes={
                "date_created",
                "date_last_invitation_email_sent",
                "date_confirmed",
                "links__get_invitation_link",
                "links__send_invitation",
            },
        )

    def _test_get_foreign_user_data_succeeds(self, caller, user):
        self._test_get_user_data_succeeds(caller, user)

    def test_can_get_own_user_data_if_caller_is_superuser(self):
        """
        Test that a superuser can query its own user data
        """
        superuser = DistributorUserFactory.create(is_superuser=True)
        self._test_get_own_user_data_succeeds(superuser)

    def test_can_get_own_user_data_if_caller_is_distributor(self):
        """
        Test that a distributor user can query its own user data
        """
        distributor_user = DistributorUserFactory.create()
        self._test_get_own_user_data_succeeds(distributor_user)

    def test_can_get_own_user_data_if_caller_is_customer(self):
        """
        Test that a customer user can query its own user data
        """
        user = CustomerUserFactory.create()
        self._test_get_own_user_data_succeeds(user)

    def test_can_get_foreign_user_data_if_caller_is_superuser(self):
        """
        Test that a superuser can query a foreign user's data
        """
        superuser = DistributorUserFactory.create(is_superuser=True)
        user = CustomerUserFactory.create()
        self._test_get_foreign_user_data_succeeds(superuser, user)

    def test_can_get_user_data_within_own_organization_if_caller_is_organization_admin(
        self,
    ):
        """
        Test that an organization admin can query a user's data (within his own organization).
        """
        organization_admin_user = CustomerUserFactory.create()
        self.assertTrue(organization_admin_user.is_organization_admin)
        user = CustomerUserFactory.create(
            organization=organization_admin_user.organization
        )
        self._test_get_foreign_user_data_succeeds(organization_admin_user, user)

    def test_can_get_user_data_of_own_customer_if_caller_is_distributor(self):
        """
        Test that a distributor can query the user data of one of his customer
        """
        distributor_user = DistributorUserFactory.create()
        customer_user = CustomerUserFactory.create(
            organization__parent_distributor=distributor_user.organization
        )
        self._test_get_foreign_user_data_succeeds(distributor_user, customer_user)

    def test_can_not_get_user_data_of_foreign_organization_if_caller_is_organization_admin(
        self,
    ):
        """
        Test that an organization admin can not query a user's data of a foreign organization.
        """
        organization_admin_user = CustomerUserFactory.create()
        self.assertTrue(organization_admin_user.is_organization_admin)
        foreign_customer_user = CustomerUserFactory.create()
        self.client.force_authenticate(organization_admin_user)
        response = self.client.get_user(foreign_customer_user.id)
        self.assertEqual(status.HTTP_404_NOT_FOUND, response.status_code, response.data)

    def test_can_not_get_foreign_user_data_if_caller_is_distributor(self):
        """
        Test that a distributor can not query a foreign user's data
        """
        distributor_user = DistributorUserFactory.create()
        foreign_customer_user = CustomerUserFactory.create()
        self.client.force_authenticate(distributor_user)
        response = self.client.get_user(foreign_customer_user.id)
        self.assertEqual(status.HTTP_404_NOT_FOUND, response.status_code, response.data)

    def test_can_not_get_foreign_user_data_if_caller_is_customer(self):
        """
        Test that a customer can not query a foreign user's data
        """
        user = CustomerUserFactory.create()
        foreign_customer_user = CustomerUserFactory.create()
        self.client.force_authenticate(user)
        response = self.client.get_user(foreign_customer_user.id)
        self.assertEqual(status.HTTP_404_NOT_FOUND, response.status_code, response.data)


class AccountsListUsersApiTests(APITestCase):
    client_class = AccountsAPIClient

    def test_can_list_all_users_if_caller_is_superuser(self):
        """
        Test that a super user can list all users
        """
        exp_users_count = get_user_model()._default_manager.count()
        superuser = DistributorUserFactory.create(is_superuser=True)
        CustomerUserFactory.create_batch(size=2)
        exp_users_count += 3

        self.client.force_authenticate(superuser)
        response = self.client.get_users()
        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        self.assertEqual(len(response.data), exp_users_count)

    def test_can_list_all_users_within_own_organization_if_caller_is_organization_admin(
        self,
    ):
        """
        Test that an organization admin user can list all accounts within his/her own organization
        """
        organization_admin_user = CustomerUserFactory.create()
        self.assertTrue(organization_admin_user.is_organization_admin)
        other_users = CustomerUserFactory.create_batch(
            size=2, organization=organization_admin_user.organization
        )

        self.client.force_authenticate(organization_admin_user)
        response = self.client.get_users()
        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        all_users = other_users + [organization_admin_user]
        self.assertEqual(
            set(customer_user.id for customer_user in all_users),
            {user["id"] for user in response.data},
        )

    def test_can_not_list_all_users_within_own_organization_if_caller_is_not_organization_admin(
        self,
    ):
        """
        Test that a user who is not the organization admin can not list accounts within his/her own organization
        """
        organization_admin_user = (
            DistributorUserFactory.create()
        )  # this will be the organization admin
        other_users = CustomerUserFactory.create_batch(
            size=2, organization=organization_admin_user.organization
        )

        self.client.force_authenticate(other_users[0])
        response = self.client.get_users(organization_id=other_users[0].organization.id)
        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        all_users = [other_users[0]]
        self.assertEqual(
            set(customer_user.id for customer_user in all_users),
            {user["id"] for user in response.data},
        )

    def test_can_list_all_users_from_own_customer_if_caller_is_distributor(self):
        """
        Test that distributor user can list all accounts from his/her customers
        """
        distributor_user = DistributorUserFactory.create()
        own_customer = CustomerFactory.create(
            parent_distributor=distributor_user.organization
        )
        customer_users = CustomerUserFactory.create_batch(
            size=2, organization=own_customer
        )

        self.client.force_authenticate(distributor_user)
        response = self.client.get_users(organization_id=own_customer.id)
        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        self.assertEqual(
            set(customer_user.id for customer_user in customer_users),
            {user["id"] for user in response.data},
        )

    def test_can_not_list_any_users_from_foreign_customer_if_caller_is_distributor(
        self,
    ):
        """
        Test that distributor user can not list any accounts from customers he does not own
        """
        distributor_user = DistributorUserFactory.create()
        foreign_customer = CustomerFactory.create()
        CustomerUserFactory.create_batch(size=2, organization=foreign_customer)

        self.client.force_authenticate(distributor_user)
        response = self.client.get_users(organization_id=foreign_customer.id)
        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        self.assertEqual([], response.data)

    def test_list_is_forbidden_if_caller_is_customer_and_not_organization_admin(self):
        """
        Test that list operation is forbidden for a non super user
        """
        organization_admin_user = CustomerUserFactory()
        user = CustomerUserFactory(organization=organization_admin_user.organization)
        self.client.force_authenticate(user)
        response = self.client.get_users()
        self.assertEqual(status.HTTP_403_FORBIDDEN, response.status_code, response.data)

    def test_can_filter_by_organization(self):
        """
        Test that a superuser can filter users by organization
        """
        superuser = DistributorUserFactory.create(is_superuser=True)
        # ensure we have users of different organizations
        customer1 = CustomerUserFactory.create()
        CustomerUserFactory.create()

        self.client.force_authenticate(superuser)
        response = self.client.get_users(organization_id=customer1.organization.id)
        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        self.assertEqual(customer1.organization.users.count(), len(response.data))


class AccountsCreateUserAPITest(APITestCase):
    client_class = AccountsAPIClient

    def _create_user_for_own_organization(self, caller, **new_user_kwargs):
        self.client.force_authenticate(caller)
        return self.client.create_user(**new_user_kwargs)

    def _create_user_for_organization(self, organization, caller, **new_user_kwargs):
        self.client.force_authenticate(caller)
        return self.client.create_user(
            organization_id=organization.id, **new_user_kwargs
        )

    def _test_create_user_for_organization_succeeds(
        self, organization, caller, **new_user_kwargs
    ):
        response = self._create_user_for_organization(
            organization, caller, **new_user_kwargs
        )
        self.assertEqual(status.HTTP_201_CREATED, response.status_code, response.data)
        self.assertTrue(
            get_user_model()
            .objects.filter(organization_id=organization.id, **new_user_kwargs)
            .exists()
        )

    def test_can_create_user_if_caller_is_superuser(self):
        """
        Test that a superuser can create a new user
        """
        self._test_create_user_for_organization_succeeds(
            organization=CustomerFactory.create(
                period_of_validity_start=None, period_of_validity_end=None
            ),
            caller=DistributorUserFactory.create(is_superuser=True),
            email="user@customer.com",
            first_name="test",
            last_name="test",
            is_active=True,
        )

    def test_create_user_mandatory_fields(self):
        """
        Test that email is mandatory when creating a new user
        """
        response = self._create_user_for_organization(
            organization=CustomerFactory.create(),
            caller=DistributorUserFactory.create(is_superuser=True),
        )
        self.assertEqual(
            status.HTTP_400_BAD_REQUEST, response.status_code, response.data
        )
        self.assert_response_data_equal(
            {
                "email": [
                    {
                        "code": "required",
                        "message": ErrorDetail(
                            "This field is required.", code="required"
                        ),
                    }
                ],
                "first_name": [
                    {
                        "code": "required",
                        "message": ErrorDetail(
                            "This field is required.", code="required"
                        ),
                    }
                ],
                "last_name": [
                    {
                        "code": "required",
                        "message": ErrorDetail(
                            "This field is required.", code="required"
                        ),
                    }
                ],
            },
            response.data,
        )

    def test_create_user_duplicate_email_is_handled(self):
        """
        Test that duplicate email is handled correctly when creating a new user
        """
        existing_user = CustomerUserFactory.create()
        response = self._create_user_for_organization(
            organization=existing_user.organization,
            caller=DistributorUserFactory.create(is_superuser=True),
            email=existing_user.email,
            first_name="test",
            last_name="test",
            is_active=True,
        )
        self.assertEqual(
            status.HTTP_400_BAD_REQUEST, response.status_code, response.data
        )
        self.assert_response_data_equal(
            {
                "email": [
                    {
                        "code": "unique",
                        "message": ErrorDetail(
                            "User with this Email address already exists.",
                            code="unique",
                        ),
                    }
                ]
            },
            response.data,
        )

    def test_create_user_first_user_is_organization_admin(self):
        """
        Test that the first user is an organization admin.
        """
        superuser = DistributorUserFactory.create(is_superuser=True)
        organization = CustomerFactory.create(
            period_of_validity_start=None,
            period_of_validity_end=None,
        )

        self._test_create_user_for_organization_succeeds(
            organization,
            caller=superuser,
            email="customer-user-new-one@customer.com",
            first_name="test",
            last_name="test",
            is_active=True,
        )
        self._test_create_user_for_organization_succeeds(
            organization,
            caller=superuser,
            email="customer-user-new-two@customer.com",
            first_name="test",
            last_name="test",
            is_active=True,
        )

        self.assertTrue(
            get_user_model()
            .objects.get(email="customer-user-new-one@customer.com")
            .is_organization_admin
        )

        self.assertFalse(
            get_user_model()
            .objects.get(email="customer-user-new-two@customer.com")
            .is_organization_admin
        )

    def test_create_user_default_configuration_is_created(self):
        response = self._create_user_for_organization(
            organization=CustomerFactory.create(),
            caller=DistributorUserFactory.create(is_superuser=True),
            email="user@customer.com",
            first_name="test",
            last_name="test",
            is_active=True,
        )
        self.assertEqual(status.HTTP_201_CREATED, response.status_code, response.data)
        self.assertTrue(
            Configuration.objects.filter(user_id=response.data["id"]).exists()
        )
        self.assertEqual(
            [
                {"name": "10 km/h", "start": 0, "end": 10, "order": 0},
                {"name": "20 km/h", "start": 11, "end": 20, "order": 1},
                {"name": "30 km/h", "start": 21, "end": 30, "order": 2},
                {"name": "40 km/h", "start": 31, "end": 40, "order": 3},
                {"name": "50 km/h", "start": 41, "end": 50, "order": 4},
                {"name": "60 km/h", "start": 51, "end": 60, "order": 5},
                {"name": "70 km/h", "start": 61, "end": 70, "order": 6},
                {"name": "80 km/h", "start": 71, "end": 80, "order": 7},
                {"name": "90 km/h", "start": 81, "end": 90, "order": 8},
                {"name": "100 km/h", "start": 91, "end": 100, "order": 9},
                {"name": "110 km/h", "start": 101, "end": 110, "order": 10},
                {"name": ">110 km/h", "start": 111, "end": 255, "order": 11},
            ],
            list(
                ConfigurationSpeedInterval.objects.filter(
                    configuration__user_id=response.data["id"]
                ).values("name", "start", "end", "order")
            ),
        )

    def test_can_create_user_for_own_customer_if_caller_is_distributor(self):
        """
        Test that a distributor can create user accounts for his own customers
        """
        _, distributor_user_no_admin = DistributorUserFactory.create_batch(
            size=2, organization=DistributorFactory()
        )
        self._test_create_user_for_organization_succeeds(
            organization=CustomerFactory.create(
                parent_distributor=distributor_user_no_admin.organization,
                period_of_validity_start=None,
                period_of_validity_end=None,
            ),
            caller=distributor_user_no_admin,
            email="user@customer.com",
            first_name="test",
            last_name="test",
            is_active=True,
        )

    def test_can_not_create_user_for_foreign_customer_if_caller_is_distributor(self):
        """
        Test that a distributor can not create user accounts for foreign customers
        """
        _, distributor_user_no_admin = DistributorUserFactory.create_batch(
            size=2, organization=DistributorFactory.create()
        )
        foreign_customer = CustomerFactory.create()
        response = self._create_user_for_organization(
            organization=foreign_customer,
            caller=distributor_user_no_admin,
            email="user@foreign-customer.com",
            first_name="test",
            last_name="test",
        )
        self.assertEqual(
            status.HTTP_400_BAD_REQUEST, response.status_code, response.data
        )
        self.assert_response_data_equal(
            {
                "organization_id": [
                    {
                        "code": "does_not_exist",
                        "message": ErrorDetail(
                            'Invalid pk "{}" - object does not exist.'.format(
                                foreign_customer.id
                            ),
                            code="does_not_exist",
                        ),
                    }
                ]
            },
            response.data,
        )

    def test_can_not_create_own_user_if_caller_is_distributor_and_not_organization_admin(
        self,
    ):
        """
        Test that a distributor can not create user accounts for him self if he/she is not the
        organization admin
        """
        _, distributor_user_no_admin = DistributorUserFactory.create_batch(
            size=2, organization=DistributorFactory()
        )
        # test: not providing an `organization_id`
        response = self._create_user_for_own_organization(
            caller=distributor_user_no_admin,
            email="user-new@distributor.com",
            first_name="test",
            last_name="test",
        )
        self.assertEqual(
            status.HTTP_400_BAD_REQUEST, response.status_code, response.data
        )
        self.assert_response_data_equal(
            {
                "organization_id": [
                    {
                        "code": "required",
                        "message": ErrorDetail(
                            "This field is required.", code="required"
                        ),
                    }
                ]
            },
            response.data,
        )
        # test: providing own `organization_id`
        response = self._create_user_for_organization(
            organization=distributor_user_no_admin.organization,
            caller=distributor_user_no_admin,
            email="user-new@distributor.com",
            first_name="test",
            last_name="test",
        )
        self.assert_response_data_equal(
            {
                "organization_id": [
                    {
                        "code": "does_not_exist",
                        "message": ErrorDetail(
                            'Invalid pk "{}" - object does not exist.'.format(
                                distributor_user_no_admin.organization.id
                            ),
                            code="does_not_exist",
                        ),
                    }
                ]
            },
            response.data,
        )

    def test_can_create_user_within_own_organization_if_caller_is_organization_admin(
        self,
    ):
        """
        Test that an organization admin can create user accounts for his/her own organization
        """
        customer_organization_admin_user = CustomerUserFactory.create()
        self._test_create_user_for_organization_succeeds(
            organization=customer_organization_admin_user.organization,
            caller=customer_organization_admin_user,
            email="user@customer.com",
            first_name="test",
            last_name="test",
            is_active=True,
        )

    def test_can_not_create_user_for_foreign_organization_if_caller_is_organization_admin(
        self,
    ):
        """
        Test that an organization admin can not create user accounts for foreign organizations
        """
        customer_organization_admin_user = CustomerUserFactory.create()
        foreign_customer = CustomerFactory.create()
        response = self._create_user_for_organization(
            organization=foreign_customer,
            caller=customer_organization_admin_user,
            email="user-new@foreign-customer.com",
            first_name="test",
            last_name="test",
        )
        self.assertEqual(
            status.HTTP_400_BAD_REQUEST, response.status_code, response.data
        )
        self.assert_response_data_equal(
            {
                "organization_id": [
                    {
                        "code": "does_not_exist",
                        "message": ErrorDetail(
                            'Invalid pk "{}" - object does not exist.'.format(
                                foreign_customer.id
                            ),
                            code="does_not_exist",
                        ),
                    }
                ]
            },
            response.data,
        )

    def test_can_not_create_any_user_if_caller_is_customer(self):
        """
        Test that a customer user can not create a new user
        """
        _, user = CustomerUserFactory.create_batch(
            size=2, organization=CustomerFactory()
        )
        response = self._create_user_for_organization(
            organization=user.organization,
            caller=user,
            email="user-new@customer.com",
            first_name="test",
            last_name="test",
        )
        self.assertEqual(status.HTTP_403_FORBIDDEN, response.status_code, response.data)

    @mock.patch("accounts.serializers.ORGANIZATION_MAX_NUMBER_OF_ACCOUNTS", 3)
    def test_can_not_create_user_if_max_users_system_limit_is_reached(self):
        """
        Test that no more users than the max users system limit can be created
        """
        customer = CustomerFactory.create()
        DistributorUserFactory.create_batch(size=3, organization=customer)
        response = self._create_user_for_organization(
            organization=customer,
            caller=DistributorUserFactory.create(is_superuser=True),
            email="user-new@customer.com",
            first_name="test",
            last_name="test",
        )
        self.assertEqual(
            status.HTTP_400_BAD_REQUEST, response.status_code, response.data
        )
        self.assertEqual("users_quota", response.data["non_field_errors"][0]["code"])

    def test_can_create_inactive_user_if_max_active_users_organization_limit_is_reached(
        self,
    ):
        """
        Test that inactive users can be created when the max. active user limit
        for the organization has been exceeded
        """
        customer_max_active_users = 2
        customer = CustomerFactory.create(max_active_users=customer_max_active_users)
        CustomerUserFactory.create_batch(
            size=customer_max_active_users, organization=customer, is_active=True
        )
        response = self._create_user_for_organization(
            organization=customer,
            caller=DistributorUserFactory.create(is_superuser=True),
            email="user-new@customer.com",
            first_name="test",
            last_name="test",
            is_active=False,
        )
        self.assertEqual(status.HTTP_201_CREATED, response.status_code, response.data)
        user = get_user_model().objects.get(id=response.data["id"])
        self.assertFalse(user.is_active)


class AccountsChangeUserAPITests(APITestCase):
    client_class = AccountsAPIClient

    def _assert_change_user_succeeds(self, user, caller, new_data, exp_qs_result_data):
        self.client.force_authenticate(caller)
        response = self.client.change_user(user.id, **new_data)
        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        self.assertTrue(
            get_user_model()
            .objects.filter(email=user.email, **exp_qs_result_data)
            .exists()
        )

    def _test_can_change_own_data(self, user):
        new_data = {
            "first_name": "James T.",
            "last_name": "Kirk",
            "organization": {
                "name": "New name",
                "unit": "New unit",
            },
        }

        exp_qs_result_data = {
            "first_name": "James T.",
            "last_name": "Kirk",
            "organization__name": user.organization.name,
            "organization__unit": user.organization.unit,
        }
        self._assert_change_user_succeeds(
            user, caller=user, new_data=new_data, exp_qs_result_data=exp_qs_result_data
        )

    def _test_can_change_data_for_user(self, user, caller):
        new_data = {
            "first_name": "James T.",
            "last_name": "Kirk",
        }
        self._assert_change_user_succeeds(
            user, caller=caller, new_data=new_data, exp_qs_result_data=new_data
        )

    def _test_can_not_change_data_for_user(self, user, caller):
        self.client.force_authenticate(caller)
        response = self.client.change_user(
            user.id, first_name="James T.", last_name="Kirk"
        )
        self.assertEqual(status.HTTP_404_NOT_FOUND, response.status_code, response.data)

    def test_can_change_own_user_data_if_caller_is_superuser(self):
        """
        Test that a superuser can change his own data (including the related organization data)
        """
        self._test_can_change_own_data(DistributorUserFactory.create(is_superuser=True))

    def test_can_change_own_user_data_if_caller_is_distributor(self):
        """
        Test that a distributor user can change his own data (including the related organization data)
        """
        self._test_can_change_own_data(DistributorUserFactory.create())

    def test_can_change_own_user_data_if_caller_is_customer(self):
        """
        Test that a customer user can change his own data (including the related organization data)
        """
        self._test_can_change_own_data(CustomerUserFactory.create())

    def test_can_not_change_own_activation_status(self):
        """
        Test that a user can not change his own activation status
        """
        user = CustomerUserFactory.create(is_active=True)
        self.client.force_authenticate(user)
        response = self.client.change_user(user.id, is_active=False)
        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        user.refresh_from_db()
        self.assertTrue(user.is_active)

    def test_can_change_own_email_and_organization_if_caller_is_superuser(self):
        """
        Test that a superuser can change its email and organization id
        """
        superuser = DistributorUserFactory.create(is_superuser=True)
        self.client.force_authenticate(superuser)
        response = self.client.change_user(
            superuser.id,
            email="bridge@enterprise.com",
            organization_id=superuser.organization.id,
        )
        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        self.assertTrue(
            get_user_model()
            .objects.filter(
                id=superuser.id,
                email="bridge@enterprise.com",
                organization_id=superuser.organization.id,
            )
            .exists()
        )

    def test_can_not_change_own_email_and_organization_if_caller_is_distributor_and_not_organization_admin(
        self,
    ):
        """
        Test that a distributor can not change its email and organization id
        """
        _, distributor_user_non_admin = DistributorUserFactory.create_batch(
            size=2, organization=DistributorFactory.create()
        )
        other_distributor = DistributorFactory.create()

        self.client.force_authenticate(distributor_user_non_admin)
        response = self.client.change_user(
            distributor_user_non_admin.id,
            email="bridge@enterprise.com",
            organization_id=other_distributor.id,
        )
        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        self.assertTrue(
            get_user_model()
            .objects.filter(
                id=distributor_user_non_admin.id,
                email=distributor_user_non_admin.email,
                organization_id=distributor_user_non_admin.organization.id,
            )
            .exists()
        )

    def test_can_not_change_own_email_and_organization_if_caller_is_customer_and_not_organization_admin(
        self,
    ):
        """
        Test that a customer can not change its email and organization id
        """
        _, customer_user = CustomerUserFactory.create_batch(
            size=2, organization=CustomerFactory.create()
        )
        self.client.force_authenticate(customer_user)
        response = self.client.change_user(
            customer_user.id,
            email="bridge@enterprise.com",
            organization_id=customer_user.organization.id,
        )
        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        self.assertTrue(
            get_user_model()
            .objects.filter(
                id=customer_user.id,
                email=customer_user.email,
                organization_id=customer_user.organization.id,
            )
            .exists()
        )

    def test_can_change_foreign_user_data_if_caller_is_superuser(self):
        """
        Test that a superuser can change the data of a foreign user
        """
        superuser = DistributorUserFactory.create(is_superuser=True)
        foreign_customer_user = CustomerUserFactory.create()
        self._test_can_change_data_for_user(foreign_customer_user, caller=superuser)

    def test_can_change_user_data_within_own_organization_if_caller_is_organization_admin(
        self,
    ):
        """
        Test that an organization admin can change the data of an user within his/her own organization
        """
        organization_admin_user, user = CustomerUserFactory.create_batch(
            size=2, organization=CustomerFactory.create()
        )
        self._test_can_change_data_for_user(user, caller=organization_admin_user)

    def test_can_change_user_data_for_own_customer_if_caller_is_distributor(self):
        """
        Test that a distributor can change the data of one of his customer users
        """
        _, distributor_user_non_admin = DistributorUserFactory.create_batch(
            size=2, organization=DistributorFactory.create()
        )
        own_customer_user = CustomerUserFactory.create(
            organization__parent_distributor=distributor_user_non_admin.organization
        )
        self._test_can_change_data_for_user(
            own_customer_user, caller=distributor_user_non_admin
        )

    def test_can_not_change_user_data_of_foreign_organization_if_caller_is_organization_admin(
        self,
    ):
        """
        Test that an organization admin can not change the data of an user of a foreign organization
        """
        customer_organization_admin = CustomerUserFactory.create()
        foreign_customer_user = CustomerUserFactory.create()
        self._test_can_not_change_data_for_user(
            foreign_customer_user, caller=customer_organization_admin
        )

    def test_can_not_change_user_data_for_foreign_customer_if_caller_is_distributor(
        self,
    ):
        """
        Test that a distributor can not change the data of foreign customer users
        """
        distributor_user = DistributorUserFactory.create()
        foreign_customer_user = CustomerUserFactory.create()
        self._test_can_not_change_data_for_user(
            foreign_customer_user, caller=distributor_user
        )

    def test_can_not_change_foreign_user_data_if_caller_is_customer(self):
        """
        Test that a customer can not change another user's data
        """
        user = CustomerUserFactory.create()
        foreign_customer_user = CustomerUserFactory.create()
        self._test_can_not_change_data_for_user(foreign_customer_user, caller=user)

    def test_can_not_change_user_activation_status_if_max_active_users_organization_limit_is_reached(
        self,
    ):
        """
        Test that no more users than the max users system limit can be created
        """
        organization_max_active_users = 4
        organization = CustomerFactory.create(
            max_active_users=organization_max_active_users
        )
        organization_admin_user = CustomerUserFactory.create(
            organization=organization, is_active=True
        )
        deactivated_user = CustomerUserFactory.create(
            organization=organization, is_active=False
        )
        CustomerUserFactory.create_batch(
            size=organization_max_active_users - 1,
            organization=organization,
            is_active=True,
        )
        self.client.force_authenticate(organization_admin_user)
        response = self.client.change_user(deactivated_user.id, is_active=True)
        self.assertEqual(
            status.HTTP_400_BAD_REQUEST, response.status_code, response.data
        )
        self.assertEqual(
            response.data["non_field_errors"][0]["code"], "active_users_quota"
        )

    def test_can_change_own_password(self):
        """
        Test that a user can change his own password
        """
        user = CustomerUserFactory()
        self.client.force_authenticate(user)
        response = self.client.set_user_password(user.id, "new_password")
        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        self.assertTrue(
            get_user_model().objects.get(id=user.id).check_password("new_password")
        )

    def test_can_change_own_password_if_user_is_not_organization_admin_and_distributor(
        self,
    ):
        """
        Test that a user can change his own password if (s)he is a distributor user
        who is not the organization admin
        """
        organization_admin_user = DistributorUserFactory()
        user = DistributorUserFactory(organization=organization_admin_user.organization)
        self.assertFalse(user.is_organization_admin)
        self.client.force_authenticate(user)
        response = self.client.set_user_password(user.id, "new_password")
        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        self.assertTrue(
            get_user_model().objects.get(id=user.id).check_password("new_password")
        )

    def test_can_change_own_password_if_user_is_superuser(self):
        """
        Test that a super user can change his own password
        """
        superuser = DistributorUserFactory(is_superuser=True)
        self.client.force_authenticate(superuser)
        response = self.client.set_user_password(superuser.id, "new_password")
        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        self.assertTrue(
            get_user_model().objects.get(id=superuser.id).check_password("new_password")
        )


class AccountsDeleteUserAPITests(APITestCase):
    client_class = AccountsAPIClient

    def _test_can_delete_own_account_if_self_is_not_confirmed_for_user(self, user):
        self.assertIsNone(user.date_confirmed)
        self.client.force_authenticate(user)
        response = self.client.delete_user(user.id)
        self.assertEqual(
            status.HTTP_204_NO_CONTENT, response.status_code, response.data
        )
        self.assertFalse(get_user_model().objects.filter(id=user.id).exists())

    def test_can_delete_own_account_if_self_is_not_confirmed_and_caller_is_superuser(
        self,
    ):
        """
        Test that a superuser can delete his self (the users aren't confirmed yet).
        Such users will be removed immediately from the system.
        """
        self._test_can_delete_own_account_if_self_is_not_confirmed_for_user(
            DistributorUserFactory.create(is_superuser=True)
        )

    def test_can_delete_own_account_if_self_is_not_confirmed_and_caller_is_distributor(
        self,
    ):
        """
        Test that a distributor user can delete his self (the users aren't confirmed yet).
        Such users will be removed immediately from the system.
        """
        self._test_can_delete_own_account_if_self_is_not_confirmed_for_user(
            DistributorUserFactory.create()
        )

    def test_can_delete_own_account_if_self_is_not_confirmed_and_caller_is_customer(
        self,
    ):
        """
        Test that a customer user can delete his self (the users aren't confirmed yet).
        Such users will be removed immediately from the system.
        """
        self._test_can_delete_own_account_if_self_is_not_confirmed_for_user(
            CustomerUserFactory.create()
        )

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_EAGER_PROPAGATES=True)
    def _test_can_delete_own_account(self, user):
        user.date_confirmed = timezone.now()
        user.save(update_fields=["date_confirmed"])
        self.assertIsNotNone(user.date_confirmed)
        self.client.force_authenticate(user)
        with mock.patch("accounts.tasks.delete_user.delay") as mock_delete_user:
            response = self.client.delete_user(user.id)
        self.assertEqual(
            status.HTTP_204_NO_CONTENT, response.status_code, response.data
        )
        self.assertTrue(get_user_model().objects.filter(id=user.id).exists())
        user.refresh_from_db()
        self.assertTrue(user.is_being_deleted)
        self.assertTrue(mock_delete_user.called)

    def test_can_delete_own_account_if_caller_is_superuser(self):
        """
        Test that a superuser user can delete his self (the user is confirmed).
        Such users won't be removed immediately from the system.
        'delete_user' task will be called to accomplish the job.
        """
        superuser = DistributorUserFactory.create(is_superuser=True)
        self._test_can_delete_own_account(superuser)

    def test_can_delete_own_account_if_caller_is_distributor(self):
        """
        Test that a distributor user can delete his self (the user is confirmed).
        Such users won't be removed immediately from the system.
        'delete_user' task will be called to accomplish the job.
        """
        distributor_user = DistributorUserFactory.create()
        self._test_can_delete_own_account(distributor_user)

    def test_can_delete_own_account_if_caller_is_customer(self):
        """
        Test that a customer user can delete his self (the user is confirmed).
        Such users won't be removed immediately from the system.
        'delete_user' task will be called to accomplish the job.
        """
        customer_user = CustomerUserFactory.create()
        self._test_can_delete_own_account(customer_user)

    def test_organization_admin_can_delete_own_account_if_last_user(self):
        """
        Test that a admin user can not delete his self if he is the last user in an organization
        """
        admin_user = CustomerUserFactory.create(is_active=True)
        self.assertTrue(admin_user.is_organization_admin)
        self._test_can_delete_own_account(admin_user)

    @mock.patch("accounts.tasks.delete_user.delay")
    def test_organization_admin_can_not_delete_own_account_if_not_last_user(
        self, mock_delete_user
    ):
        """
        Test that a admin user can not delete his self if he is not the last user in an organization
        """
        admin_user, _ = CustomerUserFactory.create_batch(
            size=2, organization=CustomerFactory(), is_active=True
        )
        self.assertTrue(admin_user.is_organization_admin)
        self.client.force_authenticate(admin_user)
        response = self.client.delete_user(admin_user.id)
        self.assertEqual(status.HTTP_409_CONFLICT, response.status_code)
        self.assertEqual("organization_admin_is_not_last_user", response.data["code"])
        self.assertTrue(get_user_model().objects.filter(id=admin_user.id).exists())
        admin_user.refresh_from_db()
        self.assertFalse(admin_user.is_being_deleted)
        self.assertFalse(mock_delete_user.called)

    def test_can_delete_foreign_user_if_caller_is_superuser(self):
        """
        Test that a super user can delete a foreign user
        """
        superuser = DistributorUserFactory.create(is_superuser=True)
        user = CustomerUserFactory()
        self.client.force_authenticate(superuser)
        response = self.client.delete_user(user.id)
        self.assertEqual(
            status.HTTP_204_NO_CONTENT, response.status_code, response.data
        )

    def test_can_delete_own_customer_user_if_caller_is_distributor_and_customer_user_has_never_been_confirmed(
        self,
    ):
        """
        Test that a distributor user can delete one of it's own customer users if the user
        has not confirmed registration yet
        """
        # ensure customer user has never been activated
        distributor_user = DistributorUserFactory.create()
        customer_user = CustomerUserFactory(
            organization__parent_distributor=distributor_user.organization,
            date_confirmed=None,
        )

        self.client.force_authenticate(distributor_user)
        response = self.client.delete_user(customer_user.id)
        self.assertEqual(
            status.HTTP_204_NO_CONTENT, response.status_code, response.data
        )

    def test_can_not_delete_foreign_user_if_caller_is_distributor(self):
        """
        Test that a distributor user can not delete a foreign user
        """
        distributor_user = DistributorUserFactory.create()
        foreign_customer_user = CustomerUserFactory(date_confirmed=None)
        self.client.force_authenticate(distributor_user)
        response = self.client.delete_user(foreign_customer_user.id)
        self.assertEqual(status.HTTP_404_NOT_FOUND, response.status_code, response.data)

    def test_can_delete_self_if_caller_is_organization_admin(self):
        """
        Test that an organization admin user can delete his/herself
        """
        organization_admin_user = CustomerUserFactory.create()
        self.client.force_authenticate(organization_admin_user)
        response = self.client.delete_user(organization_admin_user.id)
        self.assertEqual(
            status.HTTP_204_NO_CONTENT, response.status_code, response.data
        )

    def test_can_delete_user_within_own_organization_if_caller_is_organization_admin(
        self,
    ):
        """
        Test that an organization admin user can delete any organization user
        """
        organization_admin_user, organization_user = CustomerUserFactory.create_batch(
            size=2, organization=CustomerFactory.create()
        )
        self.client.force_authenticate(organization_admin_user)
        response = self.client.delete_user(organization_user.id)
        self.assertEqual(
            status.HTTP_204_NO_CONTENT, response.status_code, response.data
        )

    def test_can_not_delete_user_of_foreign_organization_if_caller_is_organization_admin(
        self,
    ):
        """
        Test that an organization admin user can not delete an user of a foreign organization
        """
        organization_admin_user = CustomerUserFactory.create()
        foreign_user = CustomerUserFactory.create()
        self.client.force_authenticate(organization_admin_user)
        response = self.client.delete_user(foreign_user.id)
        self.assertEqual(status.HTTP_404_NOT_FOUND, response.status_code, response.data)

    def test_can_not_delete_foreign_user_if_caller_is_customer(self):
        """
        Test that a customer user can not delete a foreign user
        """
        _, user = CustomerUserFactory.create_batch(size=2)
        foreign_user = CustomerUserFactory.create()
        self.client.force_authenticate(user)
        response = self.client.delete_user(foreign_user.id)
        self.assertEqual(status.HTTP_404_NOT_FOUND, response.status_code, response.data)


@patch.object(get_user_model(), "send_password_reset_email")
class AccountsSendPasswordResetAPITests(APITestCase):
    client_class = AccountsAPIClient

    def test_can_send_password_reset_mail_if_caller_is_unauthenticated(
        self, mock_reset: MagicMock
    ):
        """
        Test that anyone can send password reset email
        """
        user = CustomerUserFactory(is_active=True)
        response = self.client.send_user_password_reset_mail(user.email)
        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        mock_reset.assert_called_with(issuer_mail=None)

    def test_issuer_mail_on_send_password_reset_mail_if_caller_is_superuser(
        self, mock_reset: MagicMock
    ):
        """
        Test that the issuer mail (BCC) is set when a superuser sends password reset email
        """
        superuser = DistributorUserFactory.create(is_superuser=True)
        user = CustomerUserFactory(is_active=True)
        self.client.force_authenticate(superuser)

        response = self.client.send_user_password_reset_mail(user.email)
        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        mock_reset.assert_called_with(issuer_mail=superuser.email)

    def test_send_password_reset_silently_fails_if_email_is_not_registered(
        self, mock_reset: MagicMock
    ):
        """
        Test that no password reset email is send if email is not registered
        whilst still returning a HTTP 200 response
        """
        response = self.client.send_user_password_reset_mail(
            "not-registered-email@datacollect.com"
        )
        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        mock_reset.assert_not_called()


class AccountsConsumePasswordResetAPITest(APITestCase):
    client_class = AccountsAPIClient

    def test_can_set_new_password_if_caller_has_token(self):
        """
        Test that a user can set a new password if he has a valid token
        """
        user = CustomerUserFactory(is_active=True)

        uidb64 = urlsafe_base64_encode(force_bytes(user.id))
        token = account_confirm_token_generator.make_token(user)

        response = self.client.reset_user_password(uidb64, token, "new_password")

        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        self.assertTrue(
            get_user_model().objects.get(id=user.id).check_password("new_password")
        )

    def test_can_not_set_new_password_if_caller_has_invalid_token(self):
        """
        Test that a user can not set a new password if he has no valid token
        """
        user = CustomerUserFactory(is_active=True)

        uidb64 = urlsafe_base64_encode(force_bytes(user.id))
        token = "erb-dewufg45ht7r8duejdhd"

        response = self.client.reset_user_password(uidb64, token, "new_password")
        self.assertEqual(status.HTTP_403_FORBIDDEN, response.status_code, response.data)


@override_settings(
    URL_CLIENT_APPLICATION="https://www.mytrafficdata2.com",
)
class AccountsGetInvitationLinkAPITests(APITestCase):
    client_class = AccountsAPIClient

    def _test_get_invitation_link_succeeds(self, issuer, user):
        self.client.force_authenticate(issuer)
        response = self.client.get_invitation_link(user.id)
        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        uidb64 = urlsafe_base64_encode(force_bytes(user.id))
        token = account_confirm_token_generator.make_token(user)
        self.assert_response_data_equal(
            {
                "url": response.wsgi_request.build_absolute_uri(
                    reverse("v1:accounts:user-detail", kwargs={"pk": user.id})
                ),
                "id": user.id,
                "email": user.email,
                "invitation_link": f"https://www.mytrafficdata2.com/{accounts_settings.ACCOUNTS_CONFIRM_URL}/{uidb64}/{token}/",
            },
            response.data,
        )

    def test_can_get_invitation_link_if_caller_is_superuser(self):
        """
        Test that a superuser can get an invitation link for any user
        """
        superuser = DistributorUserFactory.create(is_superuser=True)
        foreign_user = CustomerUserFactory.create(is_active=True)
        self._test_get_invitation_link_succeeds(issuer=superuser, user=foreign_user)

    def test_can_get_invitation_link_within_own_organization_if_caller_is_organization_admin(
        self,
    ):
        """
        Test that an organization admin can can get an invitation link for another user
        within his own organization.
        """
        customer_admin_user = CustomerUserFactory.create()
        customer_user = CustomerUserFactory.create(
            is_active=True, organization=customer_admin_user.organization
        )
        self._test_get_invitation_link_succeeds(
            issuer=customer_admin_user, user=customer_user
        )

    def test_can_not_get_invitation_link_for_users_of_foreign_organization_if_caller_is_organization_admin(
        self,
    ):
        """
        Test that an organization admin can not get an invitation link for users
        of a foreign organization
        """
        customer_admin_user = CustomerUserFactory.create()
        foreign_user = CustomerUserFactory.create(is_active=True)
        self.client.force_authenticate(customer_admin_user)
        response = self.client.get_invitation_link(foreign_user.id)
        self.assertEqual(status.HTTP_404_NOT_FOUND, response.status_code, response.data)

    def test_can_not_get_invitation_link_if_caller_is_customer(self):
        """
        Test that a customer can not get an invitation link
        """
        customer_admin_user = CustomerUserFactory.create()
        foreign_user = CustomerUserFactory.create(is_active=True)
        self.client.force_authenticate(customer_admin_user)
        response = self.client.get_invitation_link(foreign_user.id)
        self.assertEqual(status.HTTP_404_NOT_FOUND, response.status_code, response.data)

    def test_can_get_invitation_link_to_own_customer_user_if_caller_is_distributor(
        self,
    ):
        """
        Test that a distributor can get an invitation link for one of its customers
        """
        distributor_admin_user = DistributorUserFactory.create()
        customer_of_distributor_user = CustomerUserFactory.create(
            is_active=True,
            organization__parent_distributor=distributor_admin_user.organization,
        )
        self._test_get_invitation_link_succeeds(
            issuer=distributor_admin_user, user=customer_of_distributor_user
        )

    def test_can_not_get_invitation_link_if_user_is_not_activated(self):
        """
        Test that one can not get an invitation link for a user that is already activated
        """
        customer_admin_user = CustomerUserFactory.create()
        customer_not_activated_user = CustomerUserFactory.create(
            organization=customer_admin_user.organization
        )
        self.client.force_authenticate(customer_admin_user)
        response = self.client.get_invitation_link(customer_not_activated_user.id)
        self.assertEqual(status.HTTP_409_CONFLICT, response.status_code, response.data)
        self.assertEqual("not_activated", response.data["code"])


class AccountsSendInvitationAPITests(APITestCase):
    client_class = AccountsAPIClient

    def _test_send_invitation_mail_succeeds(self, issuer, user):
        self.client.force_authenticate(issuer)
        with patch.object(get_user_model(), "send_invitation_email") as mock_invitation:
            response = self.client.send_user_invitation_mail(user.id)
        mock_invitation.assert_called_with(issuer_mail=issuer.email)
        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        user.refresh_from_db()
        self.assert_response_data_equal(
            _get_user_serialization(response, user), response.data
        )

    def test_can_send_invitation_email_if_caller_is_superuser(self):
        """
        Test that a superuser can send an invitation email and password reset mail to another user
        """
        superuser = DistributorUserFactory.create(is_superuser=True)
        foreign_user = CustomerUserFactory.create(is_active=True)
        self._test_send_invitation_mail_succeeds(issuer=superuser, user=foreign_user)

    def test_can_send_invitation_email_within_own_organization_if_caller_is_organization_admin(
        self,
    ):
        """
        Test that an organization admin can send an invitation email mail to another user
        within his own organization.
        """
        customer_admin_user = CustomerUserFactory.create(is_active=True)
        customer_user = CustomerUserFactory.create(
            is_active=True, organization=customer_admin_user.organization
        )
        self._test_send_invitation_mail_succeeds(
            issuer=customer_admin_user, user=customer_user
        )

    def test_can_not_send_invitation_email_to_users_of_foreign_organization_if_caller_is_organization_admin(
        self,
    ):
        """
        Test that an organization admin can not send an invitation email mail to users
        of a foreign organization
        """
        customer_admin_user = CustomerUserFactory.create()
        foreign_user = CustomerUserFactory.create(is_active=True)
        self.client.force_authenticate(customer_admin_user)
        response = self.client.send_user_invitation_mail(foreign_user.id)
        self.assertEqual(status.HTTP_404_NOT_FOUND, response.status_code, response.data)

    def test_can_not_send_invitation_email_if_caller_is_customer(self):
        """
        Test that a customer can not send an invitation email
        """
        customer_admin_user = CustomerUserFactory.create()
        customer_user = CustomerUserFactory.create(
            is_active=True, organization=customer_admin_user.organization
        )
        self.client.force_authenticate(customer_user)
        response = self.client.send_user_invitation_mail(customer_user.id)
        self.assertEqual(status.HTTP_403_FORBIDDEN, response.status_code, response.data)

    def test_can_send_invitation_email_to_own_customer_user_if_caller_is_distributor(
        self,
    ):
        """
        Test that a distributor can send an invitation email to one of its customers
        """
        distributor_admin_user = DistributorUserFactory.create()
        customer_of_distributor_user = CustomerUserFactory.create(
            is_active=True,
            organization__parent_distributor=distributor_admin_user.organization,
        )
        self._test_send_invitation_mail_succeeds(
            issuer=distributor_admin_user, user=customer_of_distributor_user
        )

    def test_can_not_send_invitation_email_to_foreign_customer_user_if_caller_is_distributor(
        self,
    ):
        """
        Test that a distributor can send an invitation email to one of its customers
        """
        distributor_admin_user = DistributorUserFactory.create()
        foreign_customer_user = CustomerUserFactory.create(is_active=True)
        self.client.force_authenticate(distributor_admin_user)
        response = self.client.send_user_invitation_mail(foreign_customer_user.id)
        self.assertEqual(status.HTTP_404_NOT_FOUND, response.status_code, response.data)

    def test_can_not_send_invitation_mail_if_user_is_not_activated(self):
        """
        Test that one can not an invitation email to a user that is not activated
        """
        customer_admin_user = CustomerUserFactory.create()
        customer_not_activated_user = CustomerUserFactory.create(
            organization=customer_admin_user.organization
        )
        self.client.force_authenticate(customer_admin_user)
        response = self.client.send_user_invitation_mail(customer_not_activated_user.id)
        self.assertEqual(status.HTTP_409_CONFLICT, response.status_code, response.data)
        self.assertEqual("not_activated", response.data["code"])


class AccountsConsumeInvitationAPITests(APITestCase):
    client_class = AccountsAPIClient

    def test_can_get_confirm_data_if_caller_has_token(self):
        """
        Test that a user can get the confirmation data for his account
        """
        customer_user = CustomerUserFactory.create(is_active=True)
        uidb64 = urlsafe_base64_encode(force_bytes(customer_user.id))
        token = account_confirm_token_generator.make_token(customer_user)

        response = self.client.get_user_confirm_data(uidb64, token)
        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        self.assert_response_data_equal(
            {
                "email": customer_user.email,
                "first_name": customer_user.first_name,
                "last_name": customer_user.last_name,
                "honorific_prefix": customer_user.honorific_prefix,
                "honorific_suffix": customer_user.honorific_suffix,
            },
            response.data,
        )

    def test_can_not_get_confirm_data_if_caller_has_invalid_token(self):
        """
        Test that a user can get the confirm data for his account
        """
        customer_user = CustomerUserFactory.create(is_active=True)

        uidb64 = urlsafe_base64_encode(force_bytes(customer_user.id))
        token = "erb-dewufg45ht7r8duejdhd"

        response = self.client.get_user_confirm_data(uidb64, token)
        self.assertEqual(status.HTTP_403_FORBIDDEN, response.status_code, response.data)

    def test_can_confirm_account_if_caller_has_token(self):
        """
        Test that a user can confirm his account
        """
        customer_user = CustomerUserFactory.create(is_active=True)

        uidb64 = urlsafe_base64_encode(force_bytes(customer_user.id))
        token = account_confirm_token_generator.make_token(customer_user)

        response = self.client.confirm_user(
            uidb64,
            token,
            "other-email@foreign-customer.com",
            "new_password",
            first_name="James T.",
            last_name="Kirk",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

        confirmed_user = get_user_model().objects.get(id=customer_user.id)

        self.assertEqual(confirmed_user.email, "other-email@foreign-customer.com")
        self.assertEqual(confirmed_user.first_name, "James T.")
        self.assertEqual(confirmed_user.last_name, "Kirk")
        self.assertTrue(confirmed_user.check_password("new_password"))
        self.assertTrue(confirmed_user.has_usable_password())

    def test_can_not_confirm_account_if_caller_has_invalid_token(self):
        """
        Test that a user can not confirm his account if he has no valid token
        """
        customer_user = CustomerUserFactory.create(is_active=True)

        uidb64 = urlsafe_base64_encode(force_bytes(customer_user.id))
        token = "erb-dewufg45ht7r8duejdhd"

        response = self.client.confirm_user(
            uidb64, token, customer_user.email, "new_password"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)


class SystemInfoAPITests(APITestCase):
    client_class = AccountsAPIClient

    def test_can_only_access_system_info_if_logged_in(self):
        """Test that logged-out user can't access system-info endpoint"""
        distributor = DistributorUserFactory.create(is_superuser=False)

        response = self.client.get_backend_system_info()
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.force_authenticate(distributor)
        with patch("builtins.open", mock_open(read_data="branch\ncommit")):
            response = self.client.get_backend_system_info()
            self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_system_info_response(self):
        """Test content of get-backend-system-info endpoint"""
        distributor = DistributorUserFactory.create(is_superuser=False)
        self.client.force_authenticate(distributor)
        with patch("builtins.open", mock_open(read_data="branch\ncommit")):
            git_branch, git_commit_hash = SystemInfoViewSet.get_git_data()

            import track_counting

            expected_data = {
                "counting_version": track_counting.__version__,
                "git_branch": git_branch,
                "git_commit_hash": git_commit_hash,
            }
            response = self.client.get_backend_system_info()

            self.assertDictEqual(response.data, expected_data)
