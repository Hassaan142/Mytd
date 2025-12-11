# -*- coding: utf-8 -*-
from __future__ import annotations

from rest_framework import mixins
from rest_framework.decorators import action
from rest_framework.viewsets import GenericViewSet

from accounts.permissions import IsAuthenticatedUser
from measuring.models import Measurement
from reporting.models import PdfReport, XlsReport, Report
from reporting.serializers import (
    PdfReportSerializer,
    PdfReportListingSerializer,
    XlsReportListingSerializer,
    XlsReportSerializer,
    ReportSerializer,
)
from utils.drf.parsers import ImageFileUploadParser
from utils.drf.views import upload_image_to_cache


class BaseReportViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    GenericViewSet,
):
    """
    API endpoint that allows Reports to be created or queried.
    """

    def get_queryset(self):
        queryset = super().get_queryset()

        if getattr(self, "swagger_fake_view", False):
            return queryset

        if not self.request.user.is_superuser:
            queryset = queryset.filter(owner=self.request.user.organization)
        return queryset

    def get_serializer(self, *args, **kwargs):
        serializer = super().get_serializer(*args, **kwargs)
        if self.action == "create":
            # ensure that a non superuser can only report his own
            # `measuring.Measurement` objects
            if not self.request.user.is_superuser:
                measurement_qs = Measurement.objects.filter(
                    owner=self.request.user.organization
                )
                serializer.fields["measurement"].queryset = measurement_qs
        return serializer

    def perform_create(self, serializer):
        serializer.save(creator=self.request.user, owner=self.request.user.organization)


class ReportViewSet(BaseReportViewSet):
    """
    API endpoint that allows Reports to be created or queried.
    """
    queryset = Report.objects.all()
    serializer_class = ReportSerializer

    def check_permissions(self, request):
        if self.action not in ("upload_logo",):
            self.permission_denied(request)
        return super().check_permissions(request)

    # TODO: always convert to JPEG?
    @action(
        detail=False,
        methods=["put"],
        url_path="upload/logo",
        url_name="upload-logo",
        parser_classes=(ImageFileUploadParser,),
        permission_classes=([IsAuthenticatedUser]),
    )
    def upload_logo(self, request):
        return upload_image_to_cache(request, "report_logo")


class PdfReportViewSet(BaseReportViewSet):
    """
    API endpoint that allows PDF Reports to be created or queried.

    retrieve:
    Return the given PDF report.

    list:
    Return a list of all the existing PDF reports.

    create:
    Create a new PDF report.
    """

    permission_classes = (IsAuthenticatedUser,)
    queryset = PdfReport.objects.all()
    serializer_class = PdfReportSerializer

    def get_serializer_class(self):
        if self.action == "list":
            return PdfReportListingSerializer
        return super().get_serializer_class()


class XlsReportViewSet(BaseReportViewSet):
    """
    API endpoint that allows XLS Reports to be created or queried.

    retrieve:
    Return the given XLS report.

    list:
    Return a list of all the existing XLS reports.

    create:
    Create a new XLS report.
    """

    permission_classes = (IsAuthenticatedUser,)
    queryset = XlsReport.objects.all()
    serializer_class = XlsReportSerializer

    def get_serializer_class(self):
        if self.action == "list":
            return XlsReportListingSerializer
        return super().get_serializer_class()
