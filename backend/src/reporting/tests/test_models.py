# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import datetime
import os
import tempfile
from io import BytesIO
from unittest import mock

import pytz
from django.core.files import File
from django.test import override_settings, TestCase
from django.utils import timezone

from measuring.analysis import Aggregates
from measuring.utils.datastructures import MeasuringObjectMultiDirection
from measuring.reporting.core.base import ReportCreator
from measuring.reporting.core.types import VehicleClasses, Weekdays
from measuring.tests.factory import ArgosMeasurementFactory
from reporting.models import PdfReport, XlsReport


class ReportingTests(TestCase):
    def setUp(self):
        self.default_speed_intervals = {
            key: list(ranges)
            for key, ranges in Aggregates.default_speed_intervals.items()
        }

    @override_settings(MEDIA_ROOT=tempfile.gettempdir())
    def test_create_pdf_report(self):
        """
        Test creation of a PDF report
        """
        measurement = ArgosMeasurementFactory(
            data_set__directions=list(MeasuringObjectMultiDirection)
        )

        config_timezone = "Europe/Vienna"
        config_start_date = measurement.data_start
        config_end_date = measurement.data_end
        config_start_time = datetime.time.min
        config_end_time = datetime.time.max
        config_time_interval = datetime.timedelta(hours=2)
        config_weekdays = PdfReport.REPORT_WEEKDAY_WORKING_DAYS
        config_vehicle_classes = ["CAR", "TRUCK"]
        site_name = measurement.measuring_site.name
        site_direction_names = {
            str(MeasuringObjectMultiDirection.N): "Oak",
            str(MeasuringObjectMultiDirection.W): "Park",
            str(MeasuringObjectMultiDirection.E): "Main",
            str(MeasuringObjectMultiDirection.NE): "Fourth",
        }
        author_logo = File(BytesIO(b"logo data"), "report.pdf")
        report_file_content = b"pdf data"

        def pdf_report_side_effect(f, *args, **kwargs):
            f.write(report_file_content)

        current_timezone = timezone.get_current_timezone()

        with mock.patch("django.utils.timezone.activate") as timezone_activate_mock:
            with mock.patch.object(
                measurement,
                "pdf_report",
                autospec=True,
                side_effect=pdf_report_side_effect,
            ) as measurement_report_mock:
                report = PdfReport.objects.create(
                    measurement=measurement,
                    creator=measurement.measuring_site.creator,
                    config_timezone=config_timezone,
                    config_start_date=config_start_date,
                    config_end_date=config_end_date,
                    config_start_time=config_start_time,
                    config_end_time=config_end_time,
                    config_time_interval=config_time_interval,
                    config_weekdays=config_weekdays,
                    config_vehicle_classes=config_vehicle_classes,
                    site_name=site_name,
                    site_direction_names=site_direction_names,
                    author_institution=measurement.owner.name,
                    author_email=measurement.creator.email,
                    author_logo=author_logo,
                )

        self.assertEqual(
            timezone_activate_mock.call_args_list,
            [((pytz.timezone("Europe/Vienna"),),), ((current_timezone,),)],
        )

        # check report generation is called properly
        measurement_report_mock.assert_called_once_with(
            mock.ANY,
            creator=ReportCreator(
                name=measurement.owner.name,
                email=measurement.creator.email,
                city=measurement.owner.address_city,
                postal_code=measurement.owner.address_postal_code,
                country_code=measurement.owner.address_postal_code,
                street=measurement.owner.address_postal_code,
                phone=measurement.owner.address_postal_code,
                logo_f=author_logo,
            ),
            period=(
                config_start_date,
                config_end_date,
            ),
            time_frame=(
                config_start_time,
                config_end_time,
            ),
            time_interval=config_time_interval,
            weekdays=tuple(getattr(Weekdays, w) for w in config_weekdays),
            vehicle_classes=tuple(config_vehicle_classes),
            vehicle_groups=measurement.creator.get_configuration().vehicle_groups,
            alt_site_name=site_name,
            alt_direction_names=site_direction_names,
            alt_direction_names_pedestrians_cls={},
            speed_metric="km/h",
            speed_intervals=self.default_speed_intervals,
        )

        self.assertTrue(report.report_file)
        self.assertEqual(report.report_file.read(), report_file_content)
        self.assertEqual(os.path.splitext(report.report_file.name)[1], ".pdf")

    @override_settings(MEDIA_ROOT=tempfile.gettempdir())
    def test_create_xls_report(self):
        """
        Test creation of a XLS report
        """
        measurement = ArgosMeasurementFactory(
            data_set__directions=list(MeasuringObjectMultiDirection)
        )

        config_timezone = "Europe/Vienna"
        config_start_date = measurement.data_start
        config_end_date = measurement.data_end
        config_start_time = datetime.time.min
        config_end_time = datetime.time.max
        config_time_interval = datetime.timedelta(hours=2)
        config_weekdays = XlsReport.REPORT_WEEKDAY_WORKING_DAYS
        config_vehicle_classes = ["CAR", "TRUCK"]
        site_name = measurement.measuring_site.name
        site_direction_names = {
            str(MeasuringObjectMultiDirection.N): "Oak",
            str(MeasuringObjectMultiDirection.W): "Park",
            str(MeasuringObjectMultiDirection.E): "Main",
            str(MeasuringObjectMultiDirection.NE): "Fourth",
        }
        report_file_content = b"xls data"

        def xls_report_side_effect(f, *args, **kwargs):
            f.write(report_file_content)

        current_timezone = timezone.get_current_timezone()

        with mock.patch("django.utils.timezone.activate") as timezone_activate_mock:
            with mock.patch.object(
                measurement,
                "xls_report",
                autospec=True,
                side_effect=xls_report_side_effect,
            ) as measurement_report_mock:
                report = XlsReport.objects.create(
                    measurement=measurement,
                    creator=measurement.measuring_site.creator,
                    config_timezone=config_timezone,
                    config_start_date=config_start_date,
                    config_end_date=config_end_date,
                    config_start_time=config_start_time,
                    config_end_time=config_end_time,
                    config_time_interval=config_time_interval,
                    config_weekdays=config_weekdays,
                    config_vehicle_classes=config_vehicle_classes,
                    site_name=site_name,
                    site_direction_names=site_direction_names,
                    author_institution=measurement.owner.name,
                    author_email=measurement.creator.email,
                )

        self.assertEqual(
            timezone_activate_mock.call_args_list,
            [((pytz.timezone("Europe/Vienna"),),), ((current_timezone,),)],
        )

        # check report generation is called properly
        measurement_report_mock.assert_called_once_with(
            mock.ANY,
            creator=ReportCreator(
                name=measurement.owner.name,
                email=measurement.creator.email,
                city=measurement.owner.address_city,
                postal_code=measurement.owner.address_postal_code,
                country_code=measurement.owner.address_postal_code,
                street=measurement.owner.address_postal_code,
                phone=measurement.owner.address_postal_code,
                logo_f=None,
            ),
            period=(
                config_start_date,
                config_end_date,
            ),
            time_frame=(
                config_start_time,
                config_end_time,
            ),
            time_interval=config_time_interval,
            weekdays=tuple(getattr(Weekdays, w) for w in config_weekdays),
            vehicle_classes=tuple(config_vehicle_classes),
            vehicle_groups=measurement.creator.get_configuration().vehicle_groups,
            alt_site_name=site_name,
            alt_direction_names=site_direction_names,
            alt_direction_names_pedestrians_cls={},
            speed_metric="km/h",
            speed_intervals=self.default_speed_intervals,
        )

        self.assertTrue(report.report_file)
        self.assertEqual(report.report_file.read(), report_file_content)
        self.assertEqual(os.path.splitext(report.report_file.name)[1], ".xlsx")
