from django.core import mail
from django.test import TestCase

from accounts.tests.factory import CustomerUserFactory
from measuring.models import Measurement, MeasuringSite
from measuring.tests.factory import (
    ArgosMeasurementFactory, MeasuringSiteFactory
)
from organizations.models import Organization
from organizations.tasks import delete_organization
from organizations.tests.factory import CustomerFactory
from reporting.models import Report


class OrganizationsTasksTests(TestCase):

    def test_task_delete_organization_deleting_organization(self):
        """
        Test that the 'delete_organization' task deletes an organization.
        """
        customer = CustomerFactory()
        CustomerUserFactory.create_batch(size=3, organization=customer)
        ArgosMeasurementFactory.create(
            data_set__data_count=10,
            reports=2,
            owner=customer,
            measuring_site=MeasuringSiteFactory(owner=customer)
        )
        # Assure some Report, ArgosMeasurementObject, Measurement and MeasuringSite data
        # associated with the organization are there.
        self.assertTrue(Report.objects.filter(measurement__owner=customer).exists())
        self.assertTrue(Measurement.objects.filter(owner=customer).exists())
        self.assertTrue(MeasuringSite.objects.filter(owner=customer).exists())
        self.assertTrue(Organization.objects.filter(pk=customer.pk).exists())
        # There should be currently 3 users in users' organization and nobody should be in the deletion process
        self.assertEqual(customer.users.count(), 3)

        delete_organization.run(customer.id)

        # No organizations users should be there now
        self.assertEqual(customer.users.count(), 0)
        # Assure all Report, Organization, Measurement and MeasuringSite data
        # associated with the organization were deleted.
        self.assertFalse(Report.objects.filter(measurement__owner=customer).exists())
        self.assertFalse(Measurement.objects.filter(owner=customer).exists())
        self.assertFalse(MeasuringSite.objects.filter(owner=customer).exists())
        self.assertFalse(Organization.objects.filter(pk=customer.pk).exists())

    def test_task_delete_organization_deleting_organization_sends_email(self):
        """
        Test that the 'delete_organization' task sends an email to the organization admin after deletion.
        """
        customer = CustomerFactory()
        CustomerUserFactory.create_batch(size=3, organization=customer)
        admin_user_email = customer.organization_admin_user.email
        delete_organization.run(customer.id)
        self.assertEqual(len(mail.outbox), 4)
        self.assertEqual(mail.outbox[3].to, [admin_user_email])
