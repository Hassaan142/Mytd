# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import BaseCommand

from accounts.conf import settings as accounts_settings

from organizations.utils import get_default_distributor
from utils.aws.credentials import aws_secrets_manager_update_or_create_secret


class Command(BaseCommand):
    help = (
        f"Create initial superuser with eMail {accounts_settings.ACCOUNTS_DJANGO_SUPERUSER_EMAIL}. "
        "Skips creation if user with this eMail already exists."
        f"If DEBUG is True password is set to {accounts_settings.ACCOUNTS_DJANGO_SUPERUSER_PASSWORD_FOR_DEBUG} else "
        f"password is generated and sent to secrets manager."
    )
    requires_migrations_checks = False
    requires_system_checks = []

    def handle(self, *args, **options):
        User = get_user_model()
        if User.objects.filter(email=accounts_settings.ACCOUNTS_DJANGO_SUPERUSER_EMAIL).exists():
            self.stdout.write(
                self.style.SUCCESS(
                    f"init-superuser: Superuser {accounts_settings.ACCOUNTS_DJANGO_SUPERUSER_EMAIL} "
                    f"already exists. Skipping."
                )
            )
            return

        superuser_password = accounts_settings.ACCOUNTS_DJANGO_SUPERUSER_PASSWORD_FOR_DEBUG
        if not settings.DEBUG:
            superuser_password = get_user_model().objects.make_random_password()
            aws_secrets_manager_update_or_create_secret(
                accounts_settings.ACCOUNTS_SECRET_KEY_SUPERUSER_PASSWORD,
                default={
                    "email": accounts_settings.ACCOUNTS_DJANGO_SUPERUSER_EMAIL,
                    "password": superuser_password,
                },
                json_value=True,
            )

        organization = get_default_distributor()
        User.objects.create_superuser(
            accounts_settings.ACCOUNTS_DJANGO_SUPERUSER_EMAIL,
            superuser_password,
            organization=organization,
            is_active=True,
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"init-superuser: "
                f"Created superuser {accounts_settings.ACCOUNTS_DJANGO_SUPERUSER_EMAIL} "
                f"with password {superuser_password if settings.DEBUG else '**********'}"
            )
        )
