# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import io
from unittest.mock import patch, Mock

from django.core.management import CommandError, call_command
from django.test import TestCase

from utils.oidc.models import OidcProvider


class GenerateKeycloakOidcLoginUrlCommandTest(TestCase):
    def setUp(self):
        self.oidc_provider = OidcProvider.objects.create(
            provider_id="sds",
            client_id="mytd2",
            client_secret="v7LIZjS3S3NFFRAXSwhD6O1wO4Kmc0s",
            authorization_endpoint="https://keycloak.mytrafficdata2.dcdev/realms/mytd2/protocol/openid-connect/auth",
        )

    @patch(
        "authlib.integrations.requests_client.OAuth2Session.create_authorization_url"
    )
    def test_generate_keycloak_oidc_login_url(self, mock_create_authorization_url):
        mock_create_authorization_url.return_value = (
            "https://example.com/authorize?response_type=code",
            None,
        )

        with patch("sys.stdout", new_callable=io.StringIO) as mock_stdout:
            call_command(
                "generate_keycloak_oidc_login_url", self.oidc_provider.provider_id
            )
            self.assertEqual(mock_stdout.getvalue(), "https://example.com/authorize?response_type=code\n")

        mock_create_authorization_url.assert_called_once_with(
            self.oidc_provider.authorization_endpoint, scope="openid"
        )

    def test_generate_keycloak_oidc_login_url_provider_not_found(self):
        with self.assertRaises(CommandError) as context:
            call_command("generate_keycloak_oidc_login_url", "invalid_id")
        self.assertIn("Provider with Id invalid_id not found", str(context.exception))
