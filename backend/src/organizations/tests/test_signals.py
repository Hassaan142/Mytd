from unittest import mock

from django.test import TestCase

from accounts.tasks import delete_user
from accounts.tests.factory import CustomerUserFactory


class OrganizationsSignalsTest(TestCase):

    @mock.patch('organizations.tasks.delete_organization.delay')
    def test_delete_organization_when_deleting_last_user(
            self,
            mock_delete_organization
    ):
        """
        Test that the organization is automatically deleted when the last user of
        the organization has been deleted.
        """
        organization_user = CustomerUserFactory()
        organization = organization_user.organization
        delete_user(organization_user.id)
        organization.refresh_from_db()
        self.assertTrue(organization.is_being_deleted)
        self.assertTrue(mock_delete_organization.called)