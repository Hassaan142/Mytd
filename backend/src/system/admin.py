import csv

from django.contrib import admin
from django.http import HttpResponse

from organizations.models import Organization
from system.models import MeasuringInstrumentUpdate, Update


@admin.action(description="Export Mailing CSV")
def export_mailing_csv(modeladmin, request, queryset):
    if queryset.count() < 1:
        modeladmin.message_user(
            request, "Please select at least one Update.", level="error"
        )
        return
    elif queryset.count() > 1:
        modeladmin.message_user(
            request, "Please select only one Update.", level="error"
        )
        return

    update = queryset.first()
    instrument_updates = MeasuringInstrumentUpdate.objects.filter(update=update)
    applicable_serials = instrument_updates.values_list(
        "measuring_instrument__serial", flat=True
    )
    organizations = Organization.objects.filter(
        instruments__serial__in=applicable_serials
    ).distinct()

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="mailing_list.csv"'

    writer = csv.writer(response)
    writer.writerow(
        [
            "EMail",
            "First Name",
            "Last Name",
            "Master Data Id",
            "Organization Name",
            "Instruments",
        ]
    )

    for organization in organizations:
        users = organization.users.all()
        instrument_serials = ",".join(
            organization.instruments.filter(updates__update=update).values_list(
                "serial", flat=True
            )
        )

        for user in users:
            writer.writerow(
                [
                    user.email,
                    user.first_name,
                    user.last_name,
                    organization.master_data_id,
                    organization.name,
                    instrument_serials,
                ]
            )

    return response


@admin.register(Update)
class UpdateAdmin(admin.ModelAdmin):
    list_display = ("version", "instrument_type", "uuid", "created_at", "updated_at")
    readonly_fields = ("uuid",)
    actions = [export_mailing_csv]


@admin.register(MeasuringInstrumentUpdate)
class MeasuringInstrumentUpdateAdmin(admin.ModelAdmin):
    list_display = ("measuring_instrument", "update", "updated_at", "applied", "file")
    list_filter = ("update",)
