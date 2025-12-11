# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import io
import os
import uuid
from abc import abstractmethod

import pytz
from django.contrib.postgres.fields import ArrayField, HStoreField
from django.core.files import File
from django.core.files.storage import default_storage
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from configurations.models import SPEED_METRIC_KMH
from measuring.utils.datastructures import MeasuringObjectMultiDirection
from measuring.reporting.core.base import ReportCreator
from measuring.reporting.core.types import VehicleClasses, Weekdays
from utils.django.models import PolymorphicBaseProxyModel, ABCModelBase
from utils.django.validators import SubKeysValidator
from utils.geo import TIMEZONE_CHOICES


def get_report_file_storage(object_parameters):
    storage = default_storage
    if hasattr(storage, "object_parameters"):
        storage.object_parameters = object_parameters
    return storage


def reports_report_file_directory_path(instance, filename):

    filename = (
        f"{instance.measurement.measuring_site or 'Report'}"
        f"{instance.measurement.data_start.strftime('%Y%m%d') if instance.measurement.data_start else ''}"
    )

    filename = filename.replace('/', '_')

    return "reports/{}/{}{}".format(instance.uuid, filename, instance.FILE_EXT)


def reports_logo_file_directory_path(instance, filename):
    return "reports/{}/report_logo{}".format(
        instance.uuid, os.path.splitext(filename)[1]
    )


class Report(PolymorphicBaseProxyModel, metaclass=ABCModelBase):
    """
    Report model
    """

    REPORT_AUTHOR_FIELDS_MAX_LEN = 45

    REPORT_WEEKDAY_MONDAY = Weekdays.MON.name
    REPORT_WEEKDAY_TUESDAY = Weekdays.TUE.name
    REPORT_WEEKDAY_WEDNESDAY = Weekdays.WED.name
    REPORT_WEEKDAY_THURSDAY = Weekdays.THU.name
    REPORT_WEEKDAY_FRIDAY = Weekdays.FRI.name
    REPORT_WEEKDAY_SATURDAY = Weekdays.SAT.name
    REPORT_WEEKDAY_SUNDAY = Weekdays.SUN.name
    REPORT_WEEKDAY_CHOICES = [
        (REPORT_WEEKDAY_MONDAY, _("Mon")),
        (REPORT_WEEKDAY_TUESDAY, _("Tue")),
        (REPORT_WEEKDAY_WEDNESDAY, _("Wen")),
        (REPORT_WEEKDAY_THURSDAY, _("Thu")),
        (REPORT_WEEKDAY_FRIDAY, _("Fri")),
        (REPORT_WEEKDAY_SATURDAY, _("Sat")),
        (REPORT_WEEKDAY_SUNDAY, _("Sun")),
    ]
    REPORT_WEEKDAY_ALL = [choice[0] for choice in REPORT_WEEKDAY_CHOICES]
    REPORT_WEEKDAY_WORKING_DAYS = [c for c in REPORT_WEEKDAY_ALL[:-2]]
    REPORT_WEEKDAY_WEEKEND = [c for c in REPORT_WEEKDAY_ALL[-2:]]

    REPORT_VEHICLE_CLASS_CAR = VehicleClasses.CAR.name
    REPORT_VEHICLE_CLASS_BICYCLE = VehicleClasses.BICYCLE.name
    REPORT_VEHICLE_CLASS_MOTORBIKE = VehicleClasses.MOTORBIKE.name
    REPORT_VEHICLE_CLASS_CAR_W_TRAILER = VehicleClasses.CAR_W_TRAILER.name
    REPORT_VEHICLE_CLASS_TRANSPORTER_W_WINDOW = VehicleClasses.TRANSPORTER_W_WINDOW.name
    REPORT_VEHICLE_CLASS_TRANSPORTER_WO_WINDOW = (
        VehicleClasses.TRANSPORTER_WO_WINDOW.name
    )
    REPORT_VEHICLE_CLASS_TRUCK = VehicleClasses.TRUCK.name
    REPORT_VEHICLE_CLASS_TRUCK_W_TRAILER = VehicleClasses.TRUCK_W_TRAILER.name
    REPORT_VEHICLE_CLASS_SEMI_TRAILER_TRUCK = VehicleClasses.SEMI_TRAILER_TRUCK.name
    REPORT_VEHICLE_CLASS_BUS = VehicleClasses.BUS.name
    REPORT_VEHICLE_CLASS_PEDESTRIAN = VehicleClasses.PEDESTRIAN.name
    # USA classes
    REPORT_VEHICLE_CLASS_PASSENGER_CAR = VehicleClasses.PASSENGER_CAR.name
    REPORT_VEHICLE_CLASS_LIGHT_TRUCK = VehicleClasses.LIGHT_TRUCK.name
    REPORT_VEHICLE_CLASS_SINGLE_UNIT_TRUCK = VehicleClasses.SINGLE_UNIT_TRUCK.name
    REPORT_VEHICLE_CLASS_COMBINATION_UNIT_TRUCK = (
        VehicleClasses.COMBINATION_UNIT_TRUCK.name
    )
    # Vehicle groups
    REPORT_VEHICLE_CLASS_VEHICLE_GROUP_1 = VehicleClasses.VEHICLE_GROUP_1.name
    REPORT_VEHICLE_CLASS_VEHICLE_GROUP_2 = VehicleClasses.VEHICLE_GROUP_2.name
    REPORT_VEHICLE_CLASS_VEHICLE_GROUP_3 = VehicleClasses.VEHICLE_GROUP_3.name
    REPORT_VEHICLE_CLASS_CHOICES = [
        (REPORT_VEHICLE_CLASS_CAR, _("Car")),
        (REPORT_VEHICLE_CLASS_BICYCLE, _("Bicycle")),
        (REPORT_VEHICLE_CLASS_MOTORBIKE, _("Motorbike")),
        (REPORT_VEHICLE_CLASS_CAR_W_TRAILER, _("Car with trailer")),
        (REPORT_VEHICLE_CLASS_TRANSPORTER_W_WINDOW, _("Transporter with window")),
        (REPORT_VEHICLE_CLASS_TRANSPORTER_WO_WINDOW, _("Transporter without window")),
        (REPORT_VEHICLE_CLASS_TRUCK, _("Truck")),
        (REPORT_VEHICLE_CLASS_TRUCK_W_TRAILER, _("Truck with trailer")),
        (REPORT_VEHICLE_CLASS_SEMI_TRAILER_TRUCK, _("Semi trailer truck")),
        (REPORT_VEHICLE_CLASS_BUS, _("Bus")),
        (REPORT_VEHICLE_CLASS_PEDESTRIAN, _("Pedestrian")),
        (REPORT_VEHICLE_CLASS_PASSENGER_CAR, _("Passenger car")),
        (REPORT_VEHICLE_CLASS_LIGHT_TRUCK, _("Light truck")),
        (REPORT_VEHICLE_CLASS_SINGLE_UNIT_TRUCK, _("Single unit truck")),
        (REPORT_VEHICLE_CLASS_COMBINATION_UNIT_TRUCK, _("Combination unit truck")),
        (REPORT_VEHICLE_CLASS_VEHICLE_GROUP_1, _("Vehicle group 1")),
        (REPORT_VEHICLE_CLASS_VEHICLE_GROUP_2, _("Vehicle group 2")),
        (REPORT_VEHICLE_CLASS_VEHICLE_GROUP_3, _("Vehicle group 3")),
    ]
    REPORT_VEHICLE_CLASS_ALL = [choice[0] for choice in REPORT_VEHICLE_CLASS_CHOICES]

    # used for building the file upload paths
    uuid = models.UUIDField(_("UUID"), default=uuid.uuid4)

    measurement = models.ForeignKey(
        "measuring.Measurement", on_delete=models.CASCADE, related_name="reports"
    )
    creator = models.ForeignKey(
        "accounts.User",
        verbose_name=_("Creator"),
        on_delete=models.CASCADE,
        related_name="created_pdf_reports",
        editable=False,
    )
    created_at = models.DateTimeField(
        _("Created at"), auto_now_add=True, editable=False
    )
    owner = models.ForeignKey(
        "organizations.Organization",
        verbose_name=_("Owner"),
        on_delete=models.PROTECT,
        blank=True,
    )

    report_file = models.FileField(
        _("Report file"),
        upload_to=reports_report_file_directory_path,
        max_length=255,
        # Use `ContentDisposition` to force download for PDF files. This is crucial since otherwise browsers might
        # open the PDF in their custom PDF viewer which fails due to the `Content-Security-Policy` settings for the
        # CloudFront distribution. This is currently the simplest workaround. Other options to tackle this problem are:
        # * generate ContentDisposition when signed URL is generated.
        #   This would require setting "Query String forwarding" in CloudFront distribution which impacts caching.
        # * adapt the Content-Security-Policy which impacts security. For chrome for example this would lead to adding
        #   `unsafe-inline` as `script-scr`. See: https://bugs.chromium.org/p/chromium/issues/detail?id=271452
        storage=get_report_file_storage(
            object_parameters={"ContentDisposition": "attachment"}
        ),
    )

    config_timezone = models.CharField(
        _("Timezone"), choices=TIMEZONE_CHOICES, max_length=100, blank=True
    )
    config_start_date = models.DateTimeField(_("Start Date"), null=True, blank=True)
    config_end_date = models.DateTimeField(_("End Date"), null=True, blank=True)
    config_start_time = models.TimeField(_("Daily Start Time"), null=True, blank=True)
    config_end_time = models.TimeField(_("Daily End Time"), null=True, blank=True)
    config_time_interval = models.DurationField(
        _("Time interval"), null=True, blank=True
    )
    config_weekdays = ArrayField(
        models.CharField(choices=REPORT_WEEKDAY_CHOICES, max_length=3),
        size=len(REPORT_WEEKDAY_CHOICES),
        verbose_name=_("Weekdays"),
        null=True,
        blank=True,
    )
    config_vehicle_classes = ArrayField(
        models.CharField(choices=REPORT_VEHICLE_CLASS_CHOICES, max_length=50),
        size=len(REPORT_VEHICLE_CLASS_CHOICES),
        verbose_name=_("Vehicle classes"),
        null=True,
        blank=True,
    )

    site_name = models.CharField(_("Site name"), max_length=30, blank=True)
    site_description = models.TextField(_("Comment"), max_length=150, blank=True)
    site_direction_names = HStoreField(
        _("Site direction names"),
        validators=[
            SubKeysValidator(
                keys=[d for d in list(MeasuringObjectMultiDirection)],
                strict=True,
            )
        ],
        null=True,
        blank=True,
    )

    author_institution = models.CharField(
        _("Institution"), max_length=REPORT_AUTHOR_FIELDS_MAX_LEN, blank=True
    )
    author_department = models.CharField(
        _("Department"), max_length=REPORT_AUTHOR_FIELDS_MAX_LEN, blank=True
    )
    author_street = models.CharField(
        _("Street"), max_length=REPORT_AUTHOR_FIELDS_MAX_LEN, blank=True
    )
    author_postal_code = models.CharField(_("Postal Code"), max_length=10, blank=True)
    author_city = models.CharField(
        _("City"), max_length=REPORT_AUTHOR_FIELDS_MAX_LEN, blank=True
    )
    author_contact = models.CharField(
        _("Name"), max_length=REPORT_AUTHOR_FIELDS_MAX_LEN, blank=True
    )
    author_country = models.CharField(
        _("Country"), max_length=REPORT_AUTHOR_FIELDS_MAX_LEN, blank=True
    )
    author_phone = models.CharField(
        _("Phone"),
        max_length=REPORT_AUTHOR_FIELDS_MAX_LEN,
        blank=True,
        help_text=_("Use this format: +49-2273-5956-0"),
    )
    author_email = models.EmailField(
        _("E-Mail"), max_length=REPORT_AUTHOR_FIELDS_MAX_LEN, blank=True
    )
    author_logo = models.ImageField(
        _("Logo"),
        upload_to=reports_logo_file_directory_path,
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

    class Meta:
        verbose_name = _("Report")
        verbose_name_plural = _("Reports")
        default_related_name = "%(class)ss"

    def __str__(self):
        return "{} (Created from {} at {})".format(
            self.measurement, self.creator, self.created_at
        )

    @property
    def alt_direction_names(self):
        # TODO: do not use measurement.argos here. Create a new report subclass for ARGOS?
        return (
            self.site_direction_names
            or self.measurement.direction_names
            or dict(
                zip(
                    self.measurement.argos.directions,
                    map(str, self.measurement.argos.directions),
                )
            )
        )

    @property
    def alt_direction_names_pedestrians_cls(self):
        # TODO: do not use measurement.argos here. Create a new report subclass for ARGOS?
        return self.measurement.get_clean_pedestrian_direction_names()

    @property
    def speed_metric(self):
        return (
            self.creator.get_configuration().speed_metric
            if self.creator
            else SPEED_METRIC_KMH
        )

    @property
    def speed_intervals(self):
        return (
            self.creator.get_configuration().speed_intervals_dict
            if self.creator
            else None
        )

    def create_report_file(self):
        file_io = io.BytesIO()

        if not self.config_timezone:
            self.config_timezone = timezone.get_current_timezone_name()

        original_timezone = None
        if self.config_timezone != timezone.get_current_timezone_name():
            original_timezone = timezone.get_current_timezone()
            timezone.activate(pytz.timezone(self.config_timezone))

        try:
            f_logo, f_logo_needs_close = (
                (
                    None,
                    False,
                )
                if not self.author_logo
                else (
                    self.author_logo.file,
                    False,
                )
                if not self.author_logo.closed
                else (
                    self.author_logo.open("rb"),
                    True,
                )
            )  # TODO: get image from cache
        except FileNotFoundError:
            f_logo = None
            f_logo_needs_close = False

        self._create_report(
            file_io,
            creator=ReportCreator(
                name=self.author_institution or self.owner.name,
                email=self.author_email,  # or self.creator.email, # PS-407
                city=self.author_city or self.owner.address_city,
                postal_code=self.author_postal_code or self.owner.address_postal_code,
                country_code=self.author_country or self.owner.address_country_code,
                street=self.author_street or self.owner.address_street,
                phone=self.author_phone or self.owner.phone,
                logo_f=f_logo,
            ),
            period=(
                self.config_start_date,
                self.config_end_date,
            ),
            time_frame=(self.config_start_time, self.config_end_time),
            time_interval=self.config_time_interval,
            weekdays=tuple(getattr(Weekdays, w) for w in self.config_weekdays or []),
            vehicle_classes=tuple(
                getattr(VehicleClasses, w) for w in self.config_vehicle_classes or []
            ),
            vehicle_groups=self.creator.get_configuration().vehicle_groups,
            alt_site_name=self.site_name,
            alt_direction_names=self.alt_direction_names,
            alt_direction_names_pedestrians_cls=self.alt_direction_names_pedestrians_cls,
            speed_metric=self.speed_metric,
            speed_intervals=self.speed_intervals,
        )

        if f_logo_needs_close:
            f_logo.close()

        if original_timezone:
            timezone.activate(original_timezone)

        self.report_file = File(file_io, "report_file.pdf")

    @abstractmethod
    def _create_report(self, f, *args, **kwargs):
        pass

    def save(self, *args, **kwargs):
        if not self.owner_id and self.creator:
            self.owner_id = self.creator.organization_id
        if not self.config_timezone:
            self.config_timezone = self.owner.timezone
        if not self.report_file:
            self.create_report_file()
        return super().save(*args, **kwargs)


class PdfReport(Report):
    """
    PDF Report
    """

    FILE_EXT = ".pdf"

    class Meta:
        proxy = True
        verbose_name = _("PDF Report")
        verbose_name_plural = _("PDF Reports")
        ordering = ["-created_at"]
        get_latest_by = "created_at"

    def _create_report(self, f, *args, **kwargs):
        self.measurement.pdf_report(f, *args, **kwargs)


class XlsReport(Report):
    """
    XLS Report
    """

    FILE_EXT = ".xlsx"

    class Meta:
        proxy = True
        verbose_name = _("XLS Report")
        verbose_name_plural = _("XLS Reports")
        ordering = ["-created_at"]
        get_latest_by = "created_at"

    def _create_report(self, f, *args, **kwargs):
        self.measurement.xls_report(f, *args, **kwargs)
