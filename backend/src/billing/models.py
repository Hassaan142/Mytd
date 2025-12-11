from __future__ import annotations

from django.contrib.postgres.fields import ArrayField
from django.core.validators import MinLengthValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from measuring.model_fields import (
    get_billing_rate_per_hour_field,
    get_measuring_site_field,
    get_billing_currency_code_field,
)


# TODO: Import And Billing Record
class Invoice(models.Model):
    # TODO: Migration to create invoices for older measurements
    # TODO: User: Show first name and last name for customers and show deleted
    #   Same for all these fields
    measuring_instruments = models.ManyToManyField(
        "measuring.MeasuringInstrument",
        verbose_name=_("Measuring Instrument"),
        related_name="postpaid_invoices",
    )

    measurement = models.OneToOneField(
        "measuring.Measurement",
        verbose_name=_("Measurement"),
        on_delete=models.SET_NULL,
        related_name="postpaid_invoice",
        null=True,
    )
    measuring_site = get_measuring_site_field(
        null=True,
        related_name="postpaid_invoices",
        on_delete=models.SET_NULL,
    )
    measurement_creator = models.ForeignKey(
        "accounts.User",
        verbose_name=_("Creator"),
        on_delete=models.SET_NULL,
        related_name="postpaid_invoices",
        null=True,
        editable=False,
    )
    measurement_owner = models.ForeignKey(
        "organizations.Organization",
        verbose_name=_("Owner"),
        on_delete=models.SET_NULL,
        related_name="postpaid_invoices",
        null=True,
        blank=True,
    )

    data_start = models.DateTimeField(_("Data start"), null=False)
    data_end = models.DateTimeField(_("Data end"), null=False)
    total_hours = models.PositiveIntegerField(null=False)
    merged_measurement = models.BooleanField(default=False)
    created_at = models.DateTimeField(
        verbose_name=_("Created at"), auto_now_add=True, editable=False
    )

    rate_per_hour = get_billing_rate_per_hour_field(null=False)
    currency_code = get_billing_currency_code_field()
    external_invoice_number = models.CharField(max_length=300, default=None, null=True)

    # Backup fields in case of deletion (Redundant but saves from using models.PROTECT)
    # Serial should be unique across distributors and customers
    measuring_instrument_serials = ArrayField(
        models.CharField(_("Serial"), max_length=250), null=True
    )
    measuring_site_name = models.CharField(_("Measuring Site Name"), max_length=150)
    measurement_creator_email = models.CharField(_("Creator Email"), max_length=320)
    field_kwargs = {"max_length": 150, "null": True, "default": None}
    measurement_creator_first_name = models.CharField(
        _("Creator First name"), **field_kwargs
    )
    measurement_creator_last_name = models.CharField(
        _("Creator Last name"), **field_kwargs
    )
    measurement_owner_uuid = models.CharField(_("Owner UUID"), **field_kwargs)
    measurement_owner_master_data_id = models.CharField(
        _("Owner Master data ID"), validators=[MinLengthValidator(2)], **field_kwargs
    )
    measurement_owner_name = models.CharField(_("Owner Name"), **field_kwargs)
    measurement_owner_parent_distributor_uuid = models.CharField(
        _("Owner's Parent Distributor UUID"), **field_kwargs
    )
    measurement_owner_parent_distributor_master_data_id = models.CharField(
        _("Owner's Parent Distributor Master data ID"), **field_kwargs
    )
    measurement_owner_parent_distributor_name = models.CharField(
        _("Owner's Parent Distributor Name"), **field_kwargs
    )

    def save(self, *args, **kwargs):
        adding = self._state.adding
        if adding:
            if self.measuring_site:
                self.measuring_site_name = self.measuring_site.name
            if self.measurement_creator:
                self.measurement_creator_email = self.measurement_creator.email
                self.measurement_creator_first_name = (
                    self.measurement_creator.first_name
                )
                self.measurement_creator_last_name = self.measurement_creator.last_name
            if self.measurement_owner:
                self.measurement_owner_uuid = self.measurement_owner.uuid
                self.measurement_owner_master_data_id = (
                    self.measurement_owner.master_data_id
                )
                self.measurement_owner_name = self.measurement_owner.name
                if self.measurement_owner.parent_distributor:
                    self.measurement_owner_parent_distributor_uuid = (
                        self.measurement_owner.parent_distributor.uuid
                    )
                    self.measurement_owner_parent_distributor_master_data_id = (
                        self.measurement_owner.parent_distributor.master_data_id
                    )
                    self.measurement_owner_parent_distributor_name = (
                        self.measurement_owner.parent_distributor.name
                    )

        invoice = super().save(*args, **kwargs)

        if adding:
            if self.measurement:
                datasets = self.measurement.data_sets.all()
                instrument_serials = []
                for dataset in datasets:
                    self.measuring_instruments.add(dataset.measuring_instrument)
                    instrument_serials.append(dataset.measuring_instrument.serial)
                self.measuring_instrument_serials = instrument_serials
                self.save(update_fields=["measuring_instrument_serials"])

        return invoice
