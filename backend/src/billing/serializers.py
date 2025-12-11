from rest_framework import serializers

from billing.models import Invoice


class InvoiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Invoice
        fields = (
            "id",
            "data_start",
            "data_end",
            "total_hours",
            "rate_per_hour",
            "currency_code",
            "measuring_instrument_serials",
            "measuring_site_name",
            "measurement_owner_master_data_id",
            "measurement_owner_name",
            "measurement_owner_parent_distributor_master_data_id",
            "measurement_owner_parent_distributor_name",
            "created_at",
            "external_invoice_number",
        )
        read_only_fields = (
            "id",
            "data_start",
            "data_end",
            "total_hours",
            "rate_per_hour",
            "currency_code",
            "measuring_instrument_serials",
            "measuring_site_name",
            "measurement_owner_master_data_id",
            "measurement_owner_name",
            "measurement_owner_parent_distributor_master_data_id",
            "measurement_owner_parent_distributor_name",
            "created_at",
        )


class SetInvoiceNumberRequestSerializer(serializers.Serializer):
    invoices = serializers.PrimaryKeyRelatedField(
        queryset=Invoice.objects.all(), many=True, required=True
    )
    external_invoice_number = serializers.CharField(
        required=True, allow_blank=False, allow_null=False, max_length=300
    )
