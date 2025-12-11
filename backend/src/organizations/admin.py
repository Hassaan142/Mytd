from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from .models import Customer, Distributor, Organization


class BaseOrganizationAdmin(admin.ModelAdmin):
    readonly_fields = (
        "uuid",
        "is_being_deleted",
    )
    list_display = ("name", "master_data_id", "is_valid")
    search_fields = ("name", "master_data_id")
    fieldsets = [
        (
            _("Base"),
            {
                "fields": (
                    "master_data_id",
                    "name",
                    "logo",
                    "unit",
                    "coordinates",
                    "timezone",
                    "homepage",
                    "phone",
                ),
            },
        ),
        (
            _("Address"),
            {
                "fields": (
                    "address_street",
                    "address_postal_code",
                    "address_city",
                    "address_region",
                    "address_country_code",
                ),
            },
        ),
        (
            _("Manage"),
            {
                "fields": (
                    "organization_admin_user",
                    "max_active_users",
                    "period_of_validity_start",
                    "period_of_validity_end",
                ),
            },
        ),
        (
            _("Quota"),
            {
                "fields": (
                    "max_quota",
                    "current_quota",
                ),
            },
        ),
        (
            _("Payment"),
            {
                "fields": ("billing_currency",),
            },
        ),
        (
            _("Internal"),
            {
                "fields": (
                    "is_being_deleted",
                    "uuid",
                ),
            },
        ),
    ]


@admin.register(Distributor)
class DistributorAdmin(BaseOrganizationAdmin):
    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        return queryset.filter(role=Organization.ROLE_DISTRIBUTOR)


@admin.register(Customer)
class CustomerAdmin(BaseOrganizationAdmin):
    list_display = BaseOrganizationAdmin.list_display + ("parent_distributor",)
    list_filter = ("parent_distributor",)

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        return queryset.filter(role=Organization.ROLE_CUSTOMER)

    def get_fieldsets(self, request, obj=None):
        fieldsets = super().get_fieldsets(request, obj)
        fieldsets[0][1]["fields"] = ("parent_distributor",) + fieldsets[0][1]["fields"]
        return fieldsets
