# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import datetime
from unittest.mock import patch, Mock

import pytz
from django.contrib.auth import get_user_model

from accounts.tests.factory import (
    CustomerUserFactory,
)
from accounts.token_claims import JwtClaims
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from utils.oidc.models import OidcProvider
from utils.tests import APITestCase, BaseApiClientMixin


class OidcAPIClientMixin(BaseApiClientMixin):
    """
    API client functionality for accounts app
    """

    def get_token_for_oidc_response(
        self, oidc_provider_id: str, authorization_response: str
    ):
        url = reverse(
            "v1:oidc:oidc-callback", kwargs={"oidc_provider_id": oidc_provider_id}
        )
        return self.post(
            url, data={"redirect_uri": authorization_response}, format="json"
        )


class OidcAPIClient(OidcAPIClientMixin, APIClient):
    """
    API client for oidc app
    """


@patch("utils.oidc.base.get_openid_config")
@patch("authlib.integrations.requests_client.OAuth2Session.fetch_token")
@patch("authlib.integrations.requests_client.OAuth2Session.get")
class OidcCallbackAPITests(APITestCase):
    client_class = OidcAPIClient

    def setUp(self):
        self.oidc_provider = OidcProvider.objects.create(
            provider_id="sds",
            client_id="mytd2",
            client_secret="v7LIZjS3S3NFFRAXSwhD6O1wO4Kmc0s",
            token_endpoint="http://keycloak:8080/realms/mytd2/protocol/openid-connect/token",
            userinfo_endpoint="http://keycloak:8080/realms/mytd2/protocol/openid-connect/userinfo",
        )

        self.authorization_response = (
            "https://keycloak.mytrafficdata2.dcdev/realms/mytd2/protocol/openid-connect/auth"
            "?response_type=code"
            "&client_id=mytd2-sds"
            "&redirect_uri=https%3A%2F%2Fmytrafficdata2.dcdev%2Fauth%2Flogin%2Foidc%2Fsds%2Fcallback"
            "&scope=openid"
            "&state=rRGea4MKbSJoJS3wz97850y04zQOWb"
        )  # generated with `generate_keycloak_oidc_login_url` management command

        self.user = CustomerUserFactory(
            is_active=True,
            organization__period_of_validity_start=datetime.datetime(
                2000, 1, 1, tzinfo=pytz.utc
            ),
        )

    def test_can_obtain_token_for_oidc_authentication_response(
        self, mock_get, mock_fetch_token, mock_get_openid_config
    ):
        """
        Test that a user can obtain a token for an OIDC authentication response
        """
        mock_get.return_value = Mock(status_code=200)
        mock_get.return_value.json.return_value = {
            "email_verified": True,
            "sub": "test",
            "email": self.user.email,
            "given_name": "Joe",
            "family_name": "Doe",
            "mytd2_customer_id": self.user.organization.master_data_id,
        }

        response = self.client.get_token_for_oidc_response(
            self.oidc_provider.provider_id, self.authorization_response
        )

        # Validate the response
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)

        # Ensure the mocks were called as expected
        mock_fetch_token.assert_called_once_with(
            self.oidc_provider.token_endpoint,
            authorization_response=self.authorization_response,
        )
        mock_get.assert_called_once_with(self.oidc_provider.userinfo_endpoint)

        self.assertEqual(status.HTTP_200_OK, response.status_code, response.data)
        token = AccessToken(response.data["access"])

        self.user.refresh_from_db()
        self.assertEqual(self.user.email, token[JwtClaims.EMAIL.value])
        self.assertEqual("Joe", self.user.first_name)
        self.assertEqual("Doe", self.user.last_name)

    def test_can_not_obtain_token_for_oidc_authentication_response_if_customer_not_exists(
        self, mock_get, mock_fetch_token, mock_get_openid_config
    ):
        """
        Test that a user can obtain a token for an OIDC authentication response
        """
        mock_get.return_value = Mock(status_code=200)
        mock_get.return_value.json.return_value = {
            "email_verified": True,
            "sub": "test",
            "email": self.user.email,
            "given_name": "Joe",
            "family_name": "Doe",
            "mytd2_customer_id": "does_not_exist",
        }

        response = self.client.get_token_for_oidc_response(
            self.oidc_provider.provider_id, self.authorization_response
        )

        # Validate the response
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual("customer_not_found", response.data[0]["code"])

    def test_user_is_created_for_oidc_authentication_response_if_user_not_exists(
        self, mock_get, mock_fetch_token, mock_get_openid_config
    ):
        """
        Test that a user is created for an OIDC authentication response if the user does not exist yet
        """
        mock_get.return_value = Mock(status_code=200)
        mock_get.return_value.json.return_value = {
            "email_verified": True,
            "sub": "test",
            "email": "not@exists.com",
            "given_name": "Joe",
            "family_name": "Doe",
            "mytd2_customer_id": self.user.organization.master_data_id,
        }

        response = self.client.get_token_for_oidc_response(
            self.oidc_provider.provider_id, self.authorization_response
        )

        # Validate the response
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(
            get_user_model().objects.filter(
                email="not@exists.com",
                first_name="Joe",
                last_name="Doe",
                is_active=True,
                organization__master_data_id=self.user.organization.master_data_id,
            ).exists()
        )
