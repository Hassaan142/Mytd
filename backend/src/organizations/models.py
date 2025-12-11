# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import datetime
import os
import uuid

import pytz
from django.conf import settings
from django.contrib import admin
from django.contrib.gis.db import models as gis_models
from django.core.validators import MaxValueValidator, MinLengthValidator, RegexValidator
from django.db import IntegrityError, models
from django.utils import timezone
from django.utils.timezone import make_aware
from django.utils.translation import gettext_lazy as _
from rest_framework.reverse import reverse

from measuring.model_fields import get_billing_currency_code_field  # noqua
from organizations.managers import CustomerManager, DistributorManager
from organizations.settings import (
    ORGANIZATION_MAX_DEFAULT_NUMBER_OF_ACTIVE_ACCOUNTS,
    ORGANIZATION_MAX_NUMBER_OF_ACCOUNTS,
)
from utils.geo import COUNTRY_CHOICES, TIMEZONE_CHOICES


def organization_directory_path(instance, filename):
    # file will be uploaded to organization_<id>/logo/<filename>
    # return 'organization_{0}/logo/{1}'.format(instance.id, filename)
    # not working since `instance.id` is not available on object creation

    # file will be uploaded to <random uuid>.<file extension>
    return "organizations/{}/logo{}".format(
        instance.uuid, os.path.splitext(filename)[1]
    )


class Organization(models.Model):
    """
    Class implementing a stakeholder's organization, which either appears as a
    distributor or as a customer.
    Single-table inheritance is used.
    An organization is related to one or more user accounts.
    """

    # used for building the file upload paths
    uuid = models.UUIDField(_("UUID"), default=uuid.uuid4)

    ROLE_CUSTOMER = 0
    ROLE_DISTRIBUTOR = 1
    ROLE_CHOICES = (
        (
            ROLE_CUSTOMER,
            _("Customer"),
        ),
        (
            ROLE_DISTRIBUTOR,
            _("Distributor"),
        ),
    )
    role = models.PositiveSmallIntegerField(
        _("Status"), choices=ROLE_CHOICES, default=ROLE_CUSTOMER, db_index=True
    )
    # is_distributor = models.BooleanField(_('Distributor Status'), default=False)

    parent_distributor = models.ForeignKey(
        "organizations.Organization",
        related_name="customers",
        null=True,
        on_delete=models.PROTECT,
        verbose_name=_("Distributor"),
        limit_choices_to={"role": ROLE_DISTRIBUTOR},
        db_index=True,
    )

    # TODO: use DB constraints for length validation (https://code.djangoproject
    #  .com/ticket/11964)
    master_data_id = models.CharField(
        _("Master data ID"),
        max_length=20,
        validators=[MinLengthValidator(2)],
        null=True,
        help_text=_(
            "Reference number from external master data system (e.g. ERP system)."
        ),
    )

    name = models.CharField(_("Name"), max_length=150)
    unit = models.CharField(_("Department"), max_length=150, blank=True)
    coordinates = gis_models.PointField(_("Coordinates"), null=True, blank=True)
    timezone = models.CharField(_("Timezone"), choices=TIMEZONE_CHOICES, max_length=100)
    homepage = models.URLField(_("Website"), blank=True)
    phone = models.CharField(
        _("Phone"),
        max_length=25,
        blank=True,
        validators=[
            RegexValidator(
                regex=r"^\+?1?\d{9,15}$",
                message=_(
                    "Phone number must be entered in the format '+49227359560'. Up to"
                    " 15 digits allowed."
                ),
            ),
        ],
    )

    logo = models.ImageField(
        _("Logo"),
        upload_to=organization_directory_path,
        max_length=255,
        width_field="logo_width",
        height_field="logo_height",
        null=True,
        blank=True,
    )
    logo_width = models.PositiveSmallIntegerField(
        _("Logo width"), null=True, editable=False
    )
    logo_height = models.PositiveSmallIntegerField(
        _("Logo height"), null=True, editable=False
    )

    address_street = models.CharField(_("Address Street"), max_length=150, blank=True)
    address_postal_code = models.CharField(_("Postal Code"), max_length=15, blank=True)
    address_city = models.CharField(_("City"), max_length=70, blank=True)
    address_region = models.CharField(_("Region"), max_length=70, blank=True)
    address_country_code = models.CharField(
        _("Country"), max_length=2, choices=COUNTRY_CHOICES
    )

    organization_admin_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="administrated_organizations",
        verbose_name=_("Admin"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )

    max_active_users = models.PositiveSmallIntegerField(
        _("Max. active users"),
        default=ORGANIZATION_MAX_DEFAULT_NUMBER_OF_ACTIVE_ACCOUNTS,
        validators=[
            MaxValueValidator(ORGANIZATION_MAX_NUMBER_OF_ACCOUNTS),
        ],
    )
    max_quota = models.PositiveIntegerField(
        verbose_name=_("Max Quota"),
        default=0,
    )
    current_quota = models.PositiveIntegerField(
        verbose_name=_("Current Quota"),
        default=0,
    )
    billing_currency = get_billing_currency_code_field()
    billing_currency.validators = []

    # Flag to mark the organization as being in the deletion process
    is_being_deleted = models.BooleanField(_("Marked for deletion?"), default=False)

    error_messages = {
        "nested_distributor": _("A distributor must not have a parent distributor."),
        "missing_distributor": _("A customer must have a parent distributor."),
    }
    period_of_validity_start = models.DateTimeField(
        _("Period of validity start date"), null=True, blank=True
    )
    period_of_validity_end = models.DateTimeField(
        _("Period of validity end date"), null=True, blank=True
    )

    class Meta:
        verbose_name = _("Organization")
        verbose_name_plural = _("Organizations")
        ordering = ["name"]

    def __str__(self):
        return self.name

    @classmethod
    def test_is_valid(cls, period_of_validity_start, period_of_validity_end):
        if period_of_validity_start is None and period_of_validity_end is None:
            return False

        return period_of_validity_start is None or (
            (period_of_validity_start or make_aware(datetime.datetime.min, pytz.UTC))
            <= timezone.now()
            <= (period_of_validity_end or make_aware(datetime.datetime.max, pytz.UTC))
        )

    @property
    @admin.display(
        boolean=True,
        description=_("Is active"),
    )
    def is_valid(self):
        return self.test_is_valid(
            self.period_of_validity_start, self.period_of_validity_end
        )

    @property
    def role_name(self):
        if self.role == Organization.ROLE_DISTRIBUTOR:
            return "distributor"
        elif self.role == Organization.ROLE_CUSTOMER:
            return "customer"

    @property
    def is_distributor(self):
        return self.role == Organization.ROLE_DISTRIBUTOR

    @property
    def is_customer(self):
        return self.role == Organization.ROLE_CUSTOMER

    @property
    def url(self):
        return self.get_absolute_url()

    def test_is_nested_distributor(self):
        return (
            self.role == self.ROLE_DISTRIBUTOR and self.parent_distributor is not None
        )

    def test_is_missing_distributor(self):
        return self.role == self.ROLE_CUSTOMER and self.parent_distributor is None

    def update_quota_from_data_set(self, data_set):
        self.current_quota += data_set.calculate_quota_hours()
        self.save(update_fields=["current_quota"])

    def save(self, *args, **kwargs):
        # don't allow nesting of organizations with distributor status
        if self.test_is_nested_distributor():
            raise IntegrityError(
                "{}: {}".format(
                    self.__class__.__name__, self.error_messages["nested_distributor"]
                )
            )
        # force non-distributor objects to always have a parent distributor assigned
        elif self.test_is_missing_distributor():
            raise IntegrityError(
                "{}: {}".format(
                    self.__class__.__name__, self.error_messages["missing_distributor"]
                )
            )

        if not self.timezone:
            self.timezone = "UTC"

        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse(
            f"v1:organizations:{self.role_name}-detail",
            kwargs={"pk": self.pk},
        )


class Customer(Organization):
    """
    Class implementing an organization which appears as a customer.
    """

    class Meta:
        proxy = True
        verbose_name = _("Customer")
        verbose_name_plural = _("Customers")
        ordering = ["name"]

    objects = CustomerManager()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.role = self.ROLE_CUSTOMER

    def save(self, *args, **kwargs):
        # force role CUSTOMER
        self.role = self.ROLE_CUSTOMER
        super().save(*args, **kwargs)


class Distributor(Organization):
    """
    Class implementing an organization which appears as a distributor.
    Distributors are assigned multiple customers
    """

    class Meta:
        proxy = True
        verbose_name = _("Distributor")
        verbose_name_plural = _("Distributors")
        ordering = ["name"]

    objects = DistributorManager()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.role = self.ROLE_DISTRIBUTOR

    def save(self, *args, **kwargs):
        # force role DISTRIBUTOR
        self.role = self.ROLE_DISTRIBUTOR
        super().save(*args, **kwargs)
