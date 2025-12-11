# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import datetime
from unittest import mock

import pytz
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core import mail
from django.template.loader import render_to_string
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.conf import settings as accounts_settings
from accounts.tests.factory import CustomerUserFactory


class UserTests(TestCase):
    """test cases for the User model"""

    @override_settings(URL_CLIENT_APPLICATION="https://www.mytrafficdata2.com")
    def test_send_password_reset_and_invitation_mail(self):
        user = CustomerUserFactory(
            id=99999  # ensure constant base64 decoded UID in email URL
        )

        uid = "OTk5OTk"
        token = "4zc-228672177ffad7da8787"

        # mock Django's the token generator to ensure a constant token
        with mock.patch.object(
            timezone,
            "now",
            return_value=datetime.datetime(2018, 10, 2, 2, tzinfo=pytz.UTC),
        ):
            with mock.patch.object(
                PasswordResetTokenGenerator, "make_token", return_value=token
            ):
                user.send_password_reset_email()
                user.send_invitation_email(issuer_mail="admin@mytrafficdata2.com")

        self.assertEqual(
            user.date_last_invitation_email_sent,
            datetime.datetime(2018, 10, 2, 2, tzinfo=pytz.UTC),
        )
        self.assertEqual(len(mail.outbox), 2)
        context = {
            "username": "user0000@test.local",
            "site_name": "myTrafficData2.com",
            "password_reset_link": f"https://www.mytrafficdata2.com/{accounts_settings.ACCOUNTS_PASSWORD_RESET_URL}/{uid}/{token}/",
            "invitation_link": f"https://www.mytrafficdata2.com/{accounts_settings.ACCOUNTS_CONFIRM_URL}/{uid}/{token}/",
        }

        self.assertEqual(
            mail.outbox[0].body,
            render_to_string("accounts/password_reset.txt", context),
        )
        self.assertEqual(mail.outbox[0].to, ["user0000@test.local"])
        self.assertEqual(
            mail.outbox[1].body, render_to_string("accounts/invitation.txt", context)
        )
        self.assertEqual(mail.outbox[1].to, ["user0000@test.local"])
        self.assertEqual(mail.outbox[1].bcc, ["admin@mytrafficdata2.com"])
