# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from django.contrib.auth.management.commands import createsuperuser
from django.core.management import CommandError

from organizations.utils import get_default_distributor


class Command(createsuperuser.Command):
    def handle(self, *args, **options):
        if not options["interactive"]:
            raise CommandError(
                "Mytd2 does not support non-interactive mode. "
                "Use the `init-superuser` management command as an alternative."
            )
        return super().handle(*args, **options)

    def get_input_data(self, field, *args, **kwargs):

        if field.name == "organization":
            return get_default_distributor()

        if field.name == "is_active":
            return True

        return super().get_input_data(field, *args, **kwargs)
