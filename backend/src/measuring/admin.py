import random
import string
import sys

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.contrib import admin, messages
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.utils.translation import gettext_lazy as _

from measuring.configuration.exceptions import (
    MeasuringInstrumentProvisioningDataValidationError,
)
from measuring.configuration.provision import argos_provision
from measuring.models import ArgosInstrumentStatus, MeasuringInstrument
from system.models import Update


def generate_rsa_key():
    key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )
    return (
        key.public_key()
        .public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode()
    )


def generate_csr():
    key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )

    csr = (
        x509.CertificateSigningRequestBuilder()
        .subject_name(
            x509.Name(
                [
                    x509.NameAttribute(x509.NameOID.COUNTRY_NAME, "DE"),
                    x509.NameAttribute(x509.NameOID.STATE_OR_PROVINCE_NAME, "CA"),
                    x509.NameAttribute(x509.NameOID.LOCALITY_NAME, "test"),
                    x509.NameAttribute(x509.NameOID.ORGANIZATION_NAME, "test"),
                    x509.NameAttribute(
                        x509.NameOID.COMMON_NAME, "Local IoT Certificate"
                    ),
                ]
            )
        )
        .sign(key, hashes.SHA256())
    )

    return csr.public_bytes(serialization.Encoding.PEM).decode()


def generate_password(length=16):
    characters = string.ascii_letters
    return "".join(random.choice(characters) for _ in range(length))


def apply_update_to_instruments(modeladmin, request, queryset):
    if request.POST.get("update"):
        update_id = request.POST.get("update")
        update = get_object_or_404(Update, pk=update_id)
        update_file = request.FILES.get("update_file")

        if not update_file and not update.file:
            modeladmin.message_user(
                request,
                "You must provide a file for the update or ensure the Update object has"
                " a file associated with it.",
                level="error",
            )
            return HttpResponseRedirect(request.get_full_path())  # Return early

        for instrument in queryset:
            try:
                update.allocate_for_instrument(instrument, patch_file=update_file)
            except Exception as e:
                modeladmin.message_user(
                    request,
                    f"Failed to apply update to {instrument.serial}: {str(e)}",
                    level="error",
                )
            else:
                modeladmin.message_user(
                    request,
                    f"Successfully applied update {update.version} to"
                    f" {instrument.serial}",
                    level="success",
                )

        return HttpResponseRedirect(request.get_full_path())

    updates = Update.objects.all()
    return render(
        request,
        "admin/apply_update.html",
        {"instruments": queryset, "updates": updates},
    )


apply_update_to_instruments.short_description = (
    "Apply updates to selected measuring instruments"
)


def provision_instruments(modeladmin, request, queryset):
    """
    Admin action to provision selected measuring instruments.
    """
    if request.method == "POST" and request.POST.get("operation_mode"):
        operation_mode = request.POST.get("operation_mode")
        jetpack_version = request.POST.get("jetpack_version", "0.0.0").strip()
        jetson_version = request.POST.get("jetson_version", "0.0.0").strip()

        for instrument in queryset:
            try:
                device_public_key = generate_rsa_key()
                system_user_password = generate_password()

                if operation_mode in ["near-realtime", "mobile_lte_mytd"]:
                    csr = generate_csr()
                else:
                    csr = None

                argos_provision(
                    measuring_instrument=instrument,
                    jetpack_version=jetpack_version,
                    jetson_version=jetson_version,
                    device_public_key=device_public_key,
                    system_user_password=system_user_password,
                    operation_mode=operation_mode,
                    csr=csr,
                )

                modeladmin.message_user(
                    request,
                    f"Successfully provisioned {instrument.serial} with operation mode"
                    f" {operation_mode}.",
                    level=messages.SUCCESS,
                )

            except MeasuringInstrumentProvisioningDataValidationError as e:
                modeladmin.message_user(
                    request,
                    f"Validation error for {instrument.serial}: {str(e)}",
                    level=messages.ERROR,
                )

        return HttpResponseRedirect(request.get_full_path())

    return render(
        request,
        "admin/provision_instruments.html",
        {
            "instruments": queryset,
            "operation_modes": [
                "mobile",
                "mobile_online",
                "permanent",
                "near-realtime",
                "mobile_lte_mytd",
            ],
        },
    )


provision_instruments.short_description = "Provision selected measuring instruments"


class ArgosMeasuringInstrumentStatusInline(admin.StackedInline):
    model = ArgosInstrumentStatus


@admin.register(MeasuringInstrument)
class MeasuringInstrumentAdmin(admin.ModelAdmin):
    readonly_fields = ["is_provision_completed"]
    fieldsets = [
        (
            _("Base"),
            {
                "fields": (
                    "serial",
                    "version",
                    "instrument_type",
                    "is_provision_completed",
                ),
            },
        ),
        (
            _("Sales model"),
            {
                "fields": (
                    "flat_rate_start_date",
                    "flat_rate_end_date",
                    "postpaid_enabled",
                    "postpaid_rate_per_hour",
                ),
            },
        ),
    ]
    list_display = (
        "serial",
        "version",
        "instrument_type",
        "is_provision_completed",
        "owner",
    )
    list_filter = ("version", "instrument_type", "owner")
    search_fields = ("serial",)
    actions = [apply_update_to_instruments, provision_instruments]

    def get_inlines(self, request, obj):
        """Hook for specifying custom inlines."""
        try:
            return [
                getattr(
                    sys.modules[__name__],
                    f"{obj.instrument_type.title()}MeasuringInstrumentStatusInline",
                )
            ]
        except AttributeError:
            return []
