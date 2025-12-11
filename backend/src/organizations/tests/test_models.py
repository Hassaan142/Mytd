from unittest import mock

import datetime

import pytz
from django.test import TestCase
from django.utils import timezone

from organizations.tests.factory import CustomerFactory


class OrganizationModelTests(TestCase):
    @mock.patch.object(
        timezone, "now", return_value=datetime.datetime(2023, 9, 22, tzinfo=pytz.UTC)
    )
    def test_is_valid(self, timezone_now_mock):
        customer = CustomerFactory(
            period_of_validity_start=(
                timezone_now_mock() - datetime.timedelta(days=1)
            ),
            period_of_validity_end=(
                timezone_now_mock() + datetime.timedelta(days=1)
            ),
        )
        self.assertTrue(customer.is_valid)

        customer.period_of_validity_start = None
        customer.save()
        self.assertTrue(customer.is_valid)

        customer.period_of_validity_start = datetime.datetime(
            2023, 9, 1, tzinfo=pytz.UTC
        )
        customer.period_of_validity_end = None
        customer.save()
        self.assertTrue(customer.is_valid)

        customer.period_of_validity_start = None
        customer.period_of_validity_end = None
        customer.save()
        self.assertFalse(customer.is_valid)

        customer.period_of_validity_start = timezone_now_mock.return_value
        customer.period_of_validity_end = timezone_now_mock.return_value
        customer.save()
        self.assertTrue(customer.is_valid)
