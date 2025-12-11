from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase

from accounts.tests.factory import CustomerUserFactory
from accounts.tasks import delete_user


class AccountsTasksTests(TestCase):

    def test_task_delete_user_deleting_user(self):
        """
        Test that the 'delete_user' task deletes a user.
        """
        user = CustomerUserFactory()
        delete_user.run(user.id)
        self.assertFalse(get_user_model().objects.filter(pk=user.pk).exists())

    def test_task_delete_sends_email(self):
        """
        Test that the 'delete_user' task send an email to the user after deletion.
        """
        user = CustomerUserFactory()
        delete_user.run(user.id)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [user.email])
