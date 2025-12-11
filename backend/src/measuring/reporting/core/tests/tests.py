# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import datetime
from io import BytesIO

import pytz
from PIL import Image
from django.test import TestCase

from measuring.reporting.core.base import ReportCreator, ReportMeasuringSite, ReportConfiguration
from measuring.reporting.core.types import VehicleClasses, Weekdays
from measuring.reporting.core.drawings import CardinalPoint
from measuring.reporting.core.pdf import create_pdf_report, IntersectionDiagramPage, \
    SingleOriginIntersectionVehicleClassesDiagramPage, VehicleClassesTimeDiagramPage, VehicleClassesTimeDiagramData
from measuring.reporting.core.tests.data.pdf import TEST_DATA_INTERSECTION, TEST_DATA_INTERSECTION_NAMES, \
    TEST_DATA_INTERSECTION_SINGLE_ORIGIN_SOUTH, TEST_DATA_TIMESTAMPS, TEST_DATA_SERIES, TEST_DATA_VEHICLE_CLASSES, \
    TEST_DATA_VEHICLE_CLASSES_NAMES
from measuring.reporting.core.tests.data.xls import TEST_DATA_ODM_TIME_SERIES_CAR
from measuring.reporting.core.xls import create_xls_report, OdmTimeSeriesWorksheet


class CreateReportTestCase(TestCase):

    def setUp(self):
        self.report_creator = ReportCreator(
            name='Verkehrsplanung',
            email='buettgenbach@stadt-koeln.com',
            city='Köln',
            postal_code='50679',
            country_code='DE',
            street='Willy-Brandt-Platz 2 ',
            phone='+49(0) 221/221-27177',
            logo_f=None
        )

        self.report_measuring_site = ReportMeasuringSite(
            name='Zentraler Gürtel',
            coordinates=(6.958307, 50.941357),
            snapshot_f=None,
            street_map_f=None
        )

        self.report_configuration = ReportConfiguration(
            timezone=pytz.UTC,
            period=(
                datetime.datetime.combine(
                    datetime.date.today() - datetime.timedelta(days=3),
                    datetime.time.min).replace(tzinfo=pytz.utc),
                datetime.datetime.combine(
                    datetime.date.today(), datetime.time.max).replace(tzinfo=pytz.utc),
            ),
            time_frame=(datetime.time.min, datetime.time.max,),
            weekdays=frozenset(Weekdays),
            vehicle_classes=frozenset((
                VehicleClasses.CAR, VehicleClasses.TRUCK, VehicleClasses.MOTORBIKE,
                VehicleClasses.TRANSPORTER_W_WINDOW, VehicleClasses.BUS,
                VehicleClasses.TRUCK_W_TRAILER, VehicleClasses.CAR_W_TRAILER,
                VehicleClasses.BICYCLE, VehicleClasses.TRANSPORTER_WO_WINDOW,
                VehicleClasses.SEMI_TRAILER_TRUCK,
            ))
        )


class CreatePdfReportTestCase(CreateReportTestCase):

    def test_create_pdf_report(self):
        """
        Test PDF report creation
        """
        f = BytesIO()
        self.report_creator.logo_f = BytesIO()
        self.report_measuring_site.snapshot_f = BytesIO()
        self.report_measuring_site.street_map_f = BytesIO()

        img_logo = Image.new('RGB', (50, 50), color='red')
        img_snapshot = Image.new('RGB', (50, 50), color='blue')
        img_street_map = Image.new('RGB', (50, 50), color='green')

        img_logo.save(self.report_creator.logo_f, format='png')
        img_snapshot.save(self.report_measuring_site.snapshot_f, format='jpeg')
        img_street_map.save(self.report_measuring_site.street_map_f, format='png')

        create_pdf_report(
            f,
            [
                IntersectionDiagramPage(TEST_DATA_INTERSECTION, TEST_DATA_INTERSECTION_NAMES),
                SingleOriginIntersectionVehicleClassesDiagramPage(
                    CardinalPoint.SOUTH,
                    TEST_DATA_INTERSECTION_SINGLE_ORIGIN_SOUTH,
                    TEST_DATA_INTERSECTION[CardinalPoint.SOUTH],
                    TEST_DATA_INTERSECTION_NAMES,
                ),
                VehicleClassesTimeDiagramPage(
                    VehicleClassesTimeDiagramData(
                        "Igelstraße",
                        TEST_DATA_TIMESTAMPS,
                        TEST_DATA_SERIES,
                        TEST_DATA_VEHICLE_CLASSES,
                        TEST_DATA_VEHICLE_CLASSES_NAMES,
                    ),
                    VehicleClassesTimeDiagramData(
                        "Fuchsstraße",
                        TEST_DATA_TIMESTAMPS,
                        TEST_DATA_SERIES,
                        TEST_DATA_VEHICLE_CLASSES,
                        TEST_DATA_VEHICLE_CLASSES_NAMES,
                    ),
                    VehicleClassesTimeDiagramData(
                        "Entenstraße",
                        TEST_DATA_TIMESTAMPS,
                        TEST_DATA_SERIES,
                        TEST_DATA_VEHICLE_CLASSES,
                        TEST_DATA_VEHICLE_CLASSES_NAMES,
                    ),
                ),
            ],
            self.report_creator,
            self.report_measuring_site,
            self.report_configuration,
        )

        self.assertGreater(f.tell(), 0)

    def test_create_pdf_report_with_no_data(self):
        """
        Test PDF report creation with no data
        """
        f = BytesIO()

        create_pdf_report(
            f,
            [
                IntersectionDiagramPage({}, TEST_DATA_INTERSECTION_NAMES),
                SingleOriginIntersectionVehicleClassesDiagramPage(
                    CardinalPoint.SOUTH, {}, {}, TEST_DATA_INTERSECTION_NAMES
                ),
                VehicleClassesTimeDiagramPage(
                    VehicleClassesTimeDiagramData(
                        "Igelstraße",
                        [],
                        [[]] * len(TEST_DATA_VEHICLE_CLASSES),
                        TEST_DATA_VEHICLE_CLASSES,
                        TEST_DATA_VEHICLE_CLASSES_NAMES,
                    ),
                    VehicleClassesTimeDiagramData(
                        "Fuchsstraße",
                        [],
                        [[]] * len(TEST_DATA_VEHICLE_CLASSES),
                        TEST_DATA_VEHICLE_CLASSES,
                        TEST_DATA_VEHICLE_CLASSES_NAMES,
                    ),
                    VehicleClassesTimeDiagramData(
                        "Entenstraße",
                        [],
                        [[]] * len(TEST_DATA_VEHICLE_CLASSES),
                        TEST_DATA_VEHICLE_CLASSES,
                        TEST_DATA_VEHICLE_CLASSES_NAMES,
                    ),
                ),
            ],
            self.report_creator,
            self.report_measuring_site,
            self.report_configuration,
        )

        self.assertGreater(f.tell(), 0)


class CreateXlsReportTestCase(CreateReportTestCase):

    def test_create_xls_report(self):
        """
        Test XLS report creation with no data
        """
        f = BytesIO()
        create_xls_report(f, [
            OdmTimeSeriesWorksheet(
                TEST_DATA_ODM_TIME_SERIES_CAR['title'],
                TEST_DATA_ODM_TIME_SERIES_CAR['direction_names'],
                TEST_DATA_ODM_TIME_SERIES_CAR['time_series_odm_records']
            )
        ], self.report_creator, self.report_measuring_site, self.report_configuration)

        self.assertGreater(f.tell(), 0)

    def test_create_xls_report_with_no_data(self):
        """
        Test XLS report creation with no data
        """
        f = BytesIO()
        create_xls_report(f, [
            OdmTimeSeriesWorksheet(
                TEST_DATA_ODM_TIME_SERIES_CAR['title'],
                TEST_DATA_ODM_TIME_SERIES_CAR['direction_names'],
                []
            )
        ], self.report_creator, self.report_measuring_site, self.report_configuration)

        self.assertGreater(f.tell(), 0)


class WeekdayTests(TestCase):

    def test_iso_weekday(self):
        self.assertEqual(7, Weekdays.SUN.iso_weekday)
        self.assertEqual(1, Weekdays.MON.iso_weekday)
        self.assertEqual(2, Weekdays.TUE.iso_weekday)
        self.assertEqual(3, Weekdays.WED.iso_weekday)
        self.assertEqual(4, Weekdays.THU.iso_weekday)
        self.assertEqual(5, Weekdays.FRI.iso_weekday)
        self.assertEqual(6, Weekdays.SAT.iso_weekday)

    def test_py_weekday(self):
        self.assertEqual(6, Weekdays.SUN.py_weekday)
        self.assertEqual(0, Weekdays.MON.py_weekday)
        self.assertEqual(1, Weekdays.TUE.py_weekday)
        self.assertEqual(2, Weekdays.WED.py_weekday)
        self.assertEqual(3, Weekdays.THU.py_weekday)
        self.assertEqual(4, Weekdays.FRI.py_weekday)
        self.assertEqual(5, Weekdays.SAT.py_weekday)

    def test_from_iso_weekday(self):
        self.assertEqual(Weekdays.SUN, Weekdays.from_iso_weekday(7))
        self.assertEqual(Weekdays.MON, Weekdays.from_iso_weekday(1))
        self.assertEqual(Weekdays.TUE, Weekdays.from_iso_weekday(2))
        self.assertEqual(Weekdays.WED, Weekdays.from_iso_weekday(3))
        self.assertEqual(Weekdays.THU, Weekdays.from_iso_weekday(4))
        self.assertEqual(Weekdays.FRI, Weekdays.from_iso_weekday(5))
        self.assertEqual(Weekdays.SAT, Weekdays.from_iso_weekday(6))

    def test_from_py_weekday(self):
        self.assertEqual(Weekdays.SUN, Weekdays.from_py_weekday(6))
        self.assertEqual(Weekdays.MON, Weekdays.from_py_weekday(0))
        self.assertEqual(Weekdays.TUE, Weekdays.from_py_weekday(1))
        self.assertEqual(Weekdays.WED, Weekdays.from_py_weekday(2))
        self.assertEqual(Weekdays.THU, Weekdays.from_py_weekday(3))
        self.assertEqual(Weekdays.FRI, Weekdays.from_py_weekday(4))
        self.assertEqual(Weekdays.SAT, Weekdays.from_py_weekday(5))
