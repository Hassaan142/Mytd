from django.db.models import Q
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet

from accounts.permissions import IsAuthenticatedUser
from billing.models import Invoice
from billing.serializers import InvoiceSerializer, SetInvoiceNumberRequestSerializer


# Create your views here.
class InvoicesViewSet(ModelViewSet):
    queryset = Invoice.objects.all().order_by("data_start")
    serializer_class = InvoiceSerializer
    permission_classes = (IsAuthenticatedUser,)
    filterset_fields = {
        "measurement_owner_master_data_id": ["exact"],
        "measurement_owner_name": ["exact"],
        "measurement_owner": ["exact"],
        "data_start": ["gte", "lte", "exact", "gt", "lt"],
        "created_at": ["gte", "lte", "exact", "gt", "lt"],
    }
    http_method_names = ["get", "put"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if not self.request.user.is_superuser:
            filters = Q()
            for determined_filter in self.determine_filters():
                filters |= determined_filter

            queryset = queryset.filter(filters)

        return queryset

    def determine_filters(self):
        return [
            Q(measurement_owner=self.request.user.organization),
            # If the relation object gets deleted
            Q(
                measurement_owner_master_data_id=self.request.user.organization.master_data_id
            ),
            Q(measurement_owner_uuid=self.request.user.organization.uuid),
            Q(measurement_owner__parent_distributor=self.request.user.organization),
            Q(
                measurement_owner_parent_distributor_master_data_id=self.request.user.organization.master_data_id
            ),
            Q(
                measurement_owner_parent_distributor_uuid=self.request.user.organization.uuid
            ),
        ]

    def get_serializer_class(self):
        if self.action == "set_invoice_number":
            return SetInvoiceNumberRequestSerializer
        return super().get_serializer_class()

    @swagger_auto_schema(request_body=SetInvoiceNumberRequestSerializer)
    @action(
        detail=False,
        url_name="set-invoice-number",
        url_path="set-invoice-number",
        methods=["put"],
    )
    def set_invoice_number(self, request):
        request_serializer: SetInvoiceNumberRequestSerializer = self.get_serializer(
            data=request.data
        )
        request_serializer.is_valid(raise_exception=True)
        requested_invoices = request_serializer.validated_data.get("invoices", [])
        invoices = self.get_queryset().filter(
            pk__in=[invoice.pk for invoice in requested_invoices]
        )
        invoices.update(
            external_invoice_number=request_serializer.validated_data.get(
                "external_invoice_number"
            )
        )
        return Response({}, status=status.HTTP_200_OK)
