# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import datetime

import factory
import factory.fuzzy
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.utils import timezone

from organizations.tests.factory import (
    DistributorFactory,
    CustomerFactory,
    OrganizationFactory,
)

__all__ = ["UserFactory", "DistributorUserFactory", "CustomerUserFactory", "USER_DEFAULT_PASSWORD"]


USER_DEFAULT_PASSWORD = "datacollect"


class UserFactory(factory.DjangoModelFactory):
    class Meta:
        model = get_user_model()

    email = factory.Sequence(lambda n: "user{:04d}@test.local".format(n))
    password = factory.PostGenerationMethodCall("set_password", USER_DEFAULT_PASSWORD)
    date_created = factory.Maybe(
        "is_active",
        no_declaration=factory.fuzzy.FuzzyDateTime(timezone.now()),
        yes_declaration=factory.fuzzy.FuzzyDateTime(
            timezone.now() - datetime.timedelta(days=10)
        ),
    )
    date_last_invitation_email_sent = factory.Maybe(
        "is_active",
        no_declaration=None,
        yes_declaration=factory.LazyAttribute(
            lambda u: u.date_created + datetime.timedelta(minutes=3)
        ),
    )
    date_confirmed = factory.Maybe(
        "is_active",
        no_declaration=None,
        yes_declaration=factory.LazyAttribute(
            lambda u: factory.fuzzy.FuzzyDateTime(
                u.date_last_invitation_email_sent + datetime.timedelta(hours=3),
                u.date_last_invitation_email_sent + datetime.timedelta(days=3),
            ).fuzz()
        ),
    )
    organization = factory.SubFactory(OrganizationFactory)

    @factory.post_generation
    def permissions(self, create, extracted, **kwargs):
        if not create:
            return

        if extracted:
            # A list of permission were passed in, use them
            for permission in extracted:
                if not isinstance(permission, Permission):
                    permission = Permission.objects.get(codename=permission)
                self.user_permissions.add(permission)


class DistributorUserFactory(UserFactory):
    organization = factory.SubFactory(DistributorFactory)


class CustomerUserFactory(UserFactory):
    organization = factory.SubFactory(CustomerFactory)
