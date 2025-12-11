# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

from rest_framework import serializers
from rest_framework.fields import CurrentUserDefault

from accounts.serializers import CurrentOwnerDefault, UserHyperlinkedRelatedField
from measuring.models import Measurement
from measuring.serializer_fields import DirectionDictField
from organizations.serializers import OrganizationHyperlinkedRelatedField
from reporting.models import PdfReport, Report, XlsReport
from utils.drf.fields import ImageFromCacheField


class ReportListingSerializer(serializers.ModelSerializer):
    """`reporting.Report` Model read-only serializer for GET listing"""

    creator = UserHyperlinkedRelatedField(read_only=True)
    owner = OrganizationHyperlinkedRelatedField(read_only=True)
    measurement = serializers.HyperlinkedRelatedField(
        "measuring:measurement-detail", queryset=Measurement.objects.all()
    )

    class Meta:
        model = Report
        fields = (
            "id",
            "url",
            "creator",
            "owner",
            "created_at",
            "measurement",
            "report_file",
        )


class ReportSerializer(ReportListingSerializer):

    creator = UserHyperlinkedRelatedField(default=CurrentUserDefault(), read_only=True)
    owner = OrganizationHyperlinkedRelatedField(
        default=CurrentOwnerDefault(), read_only=True
    )
    site_direction_names = DirectionDictField(
        child=serializers.CharField(allow_blank=True, allow_null=True), required=False
    )
    author_logo = serializers.ImageField(read_only=True)
    author_logo_key = ImageFromCacheField(
        source="author_logo", required=False, write_only=True
    )

    class Meta:
        model = Report
        fields = (
            "id",
            "url",
            "creator",
            "owner",
            "created_at",
            "measurement",
            "report_file",
            "config_timezone",
            "config_start_date",
            "config_end_date",
            "config_start_time",
            "config_end_time",
            "config_time_interval",
            "config_weekdays",
            "config_vehicle_classes",
            "site_name",
            "site_direction_names",
            # 'site_description',
            "author_institution",
            # 'author_department',
            "author_street",
            "author_postal_code",
            "author_city",
            # 'author_contact',
            "author_country",
            "author_phone",
            "author_email",
            "author_logo",
            "author_logo_key",
        )
        read_only_fields = ("report_file",)


class PdfReportListingSerializer(ReportListingSerializer):
    """`reporting.PdfReport` Model read-only serializer for GET listing"""

    url = serializers.HyperlinkedIdentityField("reporting:pdf-report-detail")

    class Meta:
        model = PdfReport
        fields = ReportListingSerializer.Meta.fields


class PdfReportSerializer(ReportSerializer):
    """`reporting.PdfReport` Model serializer"""

    url = serializers.HyperlinkedIdentityField("reporting:pdf-report-detail")

    class Meta:
        model = PdfReport
        fields = ReportSerializer.Meta.fields
        read_only_fields = ReportSerializer.Meta.read_only_fields


class XlsReportListingSerializer(ReportListingSerializer):
    """`reporting.XlsReport` Model read-only serializer for GET listing"""

    url = serializers.HyperlinkedIdentityField("reporting:xls-report-detail")

    class Meta:
        model = XlsReport
        fields = ReportListingSerializer.Meta.fields


class XlsReportSerializer(ReportSerializer):
    """`reporting.XlsReport` Model serializer"""

    url = serializers.HyperlinkedIdentityField("reporting:xls-report-detail")

    class Meta:
        model = XlsReport
        fields = ReportSerializer.Meta.fields
        read_only_fields = ReportSerializer.Meta.read_only_fields
