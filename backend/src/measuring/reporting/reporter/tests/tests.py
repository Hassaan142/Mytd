# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import datetime
import io
import itertools
from collections import OrderedDict
from unittest import mock

import factory
import pandas as pd
import pytz
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from measuring.data.tests.factory import ArgosMeasurementObjectFactory
from measuring.models import ArgosMeasurement
from measuring.reporting.core.base import (
    VEHICLE_CLASS_STR_MAP,
    ReportConfiguration,
    ReportCreator,
    ReportMeasuringSite,
)
from measuring.reporting.core.drawings import CardinalPoint as PdfCardinalPoint
from measuring.reporting.core.pdf import (
    BaseIntersectionDiagramPage,
    IntersectionDiagramPage,
    SingleOriginIntersectionVehicleClassesDiagramPage,
    VehicleClassesTimeDiagramData,
    VehicleClassesTimeDiagramPage,
)
from measuring.reporting.core.types import VehicleClasses, Weekdays
from measuring.reporting.core.xls import OdmTimeSeriesWorksheet, RawDataWorksheet
from measuring.reporting.core.xls_util import CardinalPoint as XlsCardinalPoint
from measuring.reporting.core.xls_util import LabelBy, OrderBy
from measuring.reporting.reporter.pdf import (
    ODMDiagramPagesCreator,
    OriginTimeVehicleClassDiagramPagesCreator,
    ReportPagesCreator,
    get_pdf_reporter,
)
from measuring.reporting.reporter.xls import (
    OdmTimeSeriesWorksheetCreator,
    RawDataSpeedWorksheetCreator,
    RawDataWorksheetCreator,
    ReportSheetsCreator,
    get_xls_reporter,
)
from measuring.tests.factory import ArgosMeasurementFactory
from measuring.utils.datastructures import (
    MeasuringObjectMultiDirection,
    MeasuringObjectVehicleClass,
)


class MeasurementReporterTests(TestCase):
    """test cases for the measurement reporting"""

    def test_create_report_measurement_snapshot_not_found_error(self):
        measurement = ArgosMeasurementFactory(
            data_set__directions=list(MeasuringObjectMultiDirection)
        )
        measurement.snapshot.name = "missing.jpg"
        measurement.save()

        # this should not raise FileNotFoundError
        with mock.patch(
            "measuring.reporting.reporter.pdf.create_pdf_report", autospec=True
        ):
            get_pdf_reporter("argos", measurement, creator=mock.MagicMock()).report(
                mock.MagicMock()
            )

    def test_create_report_measuring_site_street_map_not_found_error(self):
        measurement = ArgosMeasurementFactory(
            data_set__directions=list(MeasuringObjectMultiDirection)
        )
        measurement.measuring_site.static_map.name = "missing.jpg"
        measurement.measuring_site.save()

        # this should not raise FileNotFoundError
        with mock.patch(
            "measuring.reporting.reporter.pdf.create_pdf_report", autospec=True
        ):
            get_pdf_reporter("argos", measurement, creator=mock.MagicMock()).report(
                mock.MagicMock()
            )

    def test_argos_reporter(self):
        """
        Test ARGOS reports are called properly
        """
        direction_names = {
            MeasuringObjectMultiDirection.N: "NorthStreet",
            MeasuringObjectMultiDirection.S: "SouthStreet",
            MeasuringObjectMultiDirection.W: "WestStreet",
            MeasuringObjectMultiDirection.E: "EastStreet",
        }

        measurement = ArgosMeasurementFactory(
            direction_names=direction_names,
            data_set__directions=[
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
                MeasuringObjectMultiDirection.W,
            ],
            data_set__data_start=datetime.datetime(2018, 7, 3, 13, 30, tzinfo=pytz.UTC),
            data_set__data_end=datetime.datetime(2018, 7, 4, 6, 39, tzinfo=pytz.UTC),
        )
        measurement.snapshot = mock.MagicMock()
        measurement.measuring_site.static_map = mock.MagicMock()

        ArgosMeasurementObjectFactory.create_batch(
            5,
            data_set=measurement.data_set.argos,
            origin_id=factory.Iterator([1, 2, 3, 1, 4]),
            destination_id=factory.Iterator([4, 4, 2, 3, 1]),
            timestamp=factory.Iterator(
                [
                    datetime.datetime(2018, 7, 3, 13, 30, tzinfo=pytz.UTC),
                    datetime.datetime(2018, 7, 3, 15, 27, tzinfo=pytz.UTC),
                    datetime.datetime(2018, 7, 3, 21, 44, tzinfo=pytz.UTC),
                    datetime.datetime(2018, 7, 4, 1, 12, tzinfo=pytz.UTC),
                    datetime.datetime(2018, 7, 4, 6, 39, tzinfo=pytz.UTC),
                ]
            ),
            vehicle_class=factory.Iterator(
                [
                    MeasuringObjectVehicleClass.CAR,
                    MeasuringObjectVehicleClass.TRUCK,
                    MeasuringObjectVehicleClass.BUS,
                    MeasuringObjectVehicleClass.CAR,
                    MeasuringObjectVehicleClass.CAR,
                ]
            ),
        )

        file_io = io.BytesIO()
        report_kwargs = {
            "creator": ReportCreator(
                name="James Kirk",
                email="kirk@enterprise.com",
            ),
            "period": (
                timezone.localtime(
                    datetime.datetime(2018, 7, 3, 14, 30, tzinfo=pytz.UTC)
                ),
                timezone.localtime(
                    datetime.datetime(2018, 7, 4, 2, 59, tzinfo=pytz.UTC)
                ),
            ),
            "time_frame": (
                datetime.time.min,
                datetime.time.max,
            ),
            "time_interval": datetime.timedelta(hours=1),
            "weekdays": frozenset([Weekdays.TUE]),
            "vehicle_classes": [VehicleClasses.CAR, VehicleClasses.TRUCK],
            "alt_site_name": "Enterprise",
            "alt_direction_names": {
                MeasuringObjectMultiDirection.N: "Milkyway",
                MeasuringObjectMultiDirection.S: "M51",
            },
        }

        exp_direction_names = {
            MeasuringObjectMultiDirection.N: "Milkyway",
            MeasuringObjectMultiDirection.S: "M51",
            MeasuringObjectMultiDirection.W: "WestStreet",
        }

        exp_pedestrian_direction_names = {}

        exp_report_config = ReportConfiguration(
            timezone="UTC",
            period=report_kwargs["period"],
            time_frame=report_kwargs["time_frame"],
            time_interval=report_kwargs["time_interval"],
            weekdays=report_kwargs["weekdays"],
            vehicle_classes=list(report_kwargs["vehicle_classes"]),
        )

        exp_report_site = ReportMeasuringSite(
            name=report_kwargs["alt_site_name"],
            coordinates=measurement.coordinates.tuple,
            snapshot_f=measurement.snapshot.open(),
            street_map_f=measurement.measuring_site.static_map.open(),
        )

        exp_report_pages = exp_report_sheets = [mock.MagicMock()]
        exp_args = (
            file_io,
            exp_report_pages,
            report_kwargs["creator"],
            exp_report_site,
            exp_report_config,
        )

        exp_data_obj = {
            "origin_id": 2,
            "destination_id": 4,
            "vehicle_class": MeasuringObjectVehicleClass.TRUCK,
        }

        with mock.patch(
            "measuring.reporting.reporter.pdf.create_pdf_report", autospec=True
        ) as create_pdf_report_mock:
            page_creator_mock = mock.create_autospec(ReportPagesCreator)
            page_creator_mock.return_value.get_report_pages.return_value = (
                exp_report_pages
            )
            get_pdf_reporter(
                "argos",
                measurement,
                page_creators=[page_creator_mock],
                **report_kwargs,
            ).report(file_io)
        # test `create_pdf_report` was called properly
        create_pdf_report_mock.assert_called_once_with(*exp_args)
        # test file like objects were closed properly
        measurement.snapshot.open.return_value.close.assert_called()
        measurement.measuring_site.static_map.open.return_value.close.assert_called()
        page_creator_mock.assert_called_once_with(
            mock.ANY,
            exp_direction_names,
            exp_report_config,
            direction_names_pedestrians_cls={},
            # snapshot=mock.ANY,
            pedestrian_polygons_lists=mock.ANY,
        )

        self.assertEqual(
            exp_data_obj,
            page_creator_mock.call_args[0][0].query_set.values(
                "origin_id",
                "destination_id",
                "vehicle_class",
            )[0],
        )

        with mock.patch(
            "measuring.reporting.reporter.xls.create_xls_report", autospec=True
        ) as create_xls_report_mock:
            sheet_creator_mock = mock.create_autospec(ReportSheetsCreator)
            sheet_creator_mock.return_value.get_report_sheets.return_value = (
                exp_report_sheets
            )
            get_xls_reporter(
                "argos",
                measurement,
                sheet_creators=[sheet_creator_mock],
                **report_kwargs,
            ).report(file_io)
        # test `create_xls_report` was called properly
        create_xls_report_mock.assert_called_once_with(*exp_args)
        # test sheet creator was called properly
        # test page creator was called properly
        sheet_creator_mock.assert_called_once_with(
            mock.ANY,
            exp_direction_names,
            exp_pedestrian_direction_names,
            exp_report_config,
        )
        self.assertEqual(
            exp_data_obj,
            page_creator_mock.call_args[0][0].query_set.values(
                "origin_id",
                "destination_id",
                "vehicle_class",
            )[0],
        )


class MeasurementPdfReporterTests(TestCase):
    """test cases for the measurement PDF reporting"""

    def setUp(self):
        """Set up test class by loading the fixtures and running custom command"""
        call_command("load_data", "measurement.json", verbosity=0)
        # self.refresh_continuous_aggregate()

    def test_odm_diagram_pages_creation(self):
        """test the creation of ODM diagram pages"""
        measurement = ArgosMeasurement.objects.get(id=1)

        alt_direction_names = {
            PdfCardinalPoint.NORTH: "Milkyway",
            PdfCardinalPoint.SOUTH: "M51",
        }

        creator = ODMDiagramPagesCreator(
            measurement.analyze(),
            direction_names=alt_direction_names,
            configuration=None,
        )

        pages = creator.get_report_pages()

        exp_intersect_data = {
            PdfCardinalPoint.NORTH: {
                PdfCardinalPoint.SOUTH: 290,
                PdfCardinalPoint.WEST: 5,
                PdfCardinalPoint.EAST: 172,
            },
            PdfCardinalPoint.SOUTH: {
                PdfCardinalPoint.NORTH: 283,
                PdfCardinalPoint.WEST: 67,
            },
            PdfCardinalPoint.WEST: {
                PdfCardinalPoint.SOUTH: 76,
                PdfCardinalPoint.NORTH: 52,
                PdfCardinalPoint.EAST: 188,
            },
            PdfCardinalPoint.EAST: {
                PdfCardinalPoint.NORTH: 151,
                PdfCardinalPoint.WEST: 161,
                PdfCardinalPoint.SOUTH: 34,
            },
        }

        exp_intersect_east_data = {
            PdfCardinalPoint.NORTH: OrderedDict(
                (
                    ("CAR", 129),
                    ("BICYCLE", 5),
                    ("MOTORBIKE", 0),
                    ("CAR_W_TRAILER", 2),
                    ("TRANSPORTER_W_WINDOW", 4),
                    ("TRANSPORTER_WO_WINDOW", 3),
                    ("TRUCK", 6),
                    ("TRUCK_W_TRAILER", 2),
                    ("SEMI_TRAILER_TRUCK", 0),
                    ("BUS", 0),
                    ("PASSENGER_CAR", 0),
                    ("LIGHT_TRUCK", 0),
                    ("SINGLE_UNIT_TRUCK", 0),
                    ("COMBINATION_UNIT_TRUCK", 0),
                )
            ),
            PdfCardinalPoint.SOUTH: OrderedDict(
                (
                    ("CAR", 29),
                    ("BICYCLE", 0),
                    ("MOTORBIKE", 1),
                    ("CAR_W_TRAILER", 0),
                    ("TRANSPORTER_W_WINDOW", 0),
                    ("TRANSPORTER_WO_WINDOW", 2),
                    ("TRUCK", 0),
                    ("TRUCK_W_TRAILER", 0),
                    ("SEMI_TRAILER_TRUCK", 0),
                    ("BUS", 2),
                    ("PASSENGER_CAR", 0),
                    ("LIGHT_TRUCK", 0),
                    ("SINGLE_UNIT_TRUCK", 0),
                    ("COMBINATION_UNIT_TRUCK", 0),
                )
            ),
            PdfCardinalPoint.WEST: OrderedDict(
                (
                    ("CAR", 138),
                    ("BICYCLE", 0),
                    ("MOTORBIKE", 5),
                    ("CAR_W_TRAILER", 2),
                    ("TRANSPORTER_W_WINDOW", 4),
                    ("TRANSPORTER_WO_WINDOW", 9),
                    ("TRUCK", 3),
                    ("TRUCK_W_TRAILER", 0),
                    ("SEMI_TRAILER_TRUCK", 0),
                    ("BUS", 0),
                    ("PASSENGER_CAR", 0),
                    ("LIGHT_TRUCK", 0),
                    ("SINGLE_UNIT_TRUCK", 0),
                    ("COMBINATION_UNIT_TRUCK", 0),
                )
            ),
        }

        exp_intersect_north_data = {
            PdfCardinalPoint.EAST: OrderedDict(
                (
                    ("CAR", 136),
                    ("BICYCLE", 11),
                    ("MOTORBIKE", 1),
                    ("CAR_W_TRAILER", 1),
                    ("TRANSPORTER_W_WINDOW", 3),
                    ("TRANSPORTER_WO_WINDOW", 9),
                    ("TRUCK", 5),
                    ("TRUCK_W_TRAILER", 6),
                    ("SEMI_TRAILER_TRUCK", 0),
                    ("BUS", 0),
                    ("PASSENGER_CAR", 0),
                    ("LIGHT_TRUCK", 0),
                    ("SINGLE_UNIT_TRUCK", 0),
                    ("COMBINATION_UNIT_TRUCK", 0),
                )
            ),
            PdfCardinalPoint.SOUTH: OrderedDict(
                (
                    ("CAR", 250),
                    ("BICYCLE", 0),
                    ("MOTORBIKE", 0),
                    ("CAR_W_TRAILER", 3),
                    ("TRANSPORTER_W_WINDOW", 11),
                    ("TRANSPORTER_WO_WINDOW", 11),
                    ("TRUCK", 5),
                    ("TRUCK_W_TRAILER", 6),
                    ("SEMI_TRAILER_TRUCK", 0),
                    ("BUS", 4),
                    ("PASSENGER_CAR", 0),
                    ("LIGHT_TRUCK", 0),
                    ("SINGLE_UNIT_TRUCK", 0),
                    ("COMBINATION_UNIT_TRUCK", 0),
                )
            ),
            PdfCardinalPoint.WEST: OrderedDict(
                (
                    ("CAR", 3),
                    ("BICYCLE", 1),
                    ("MOTORBIKE", 0),
                    ("CAR_W_TRAILER", 0),
                    ("TRANSPORTER_W_WINDOW", 0),
                    ("TRANSPORTER_WO_WINDOW", 1),
                    ("TRUCK", 0),
                    ("TRUCK_W_TRAILER", 0),
                    ("SEMI_TRAILER_TRUCK", 0),
                    ("BUS", 0),
                    ("PASSENGER_CAR", 0),
                    ("LIGHT_TRUCK", 0),
                    ("SINGLE_UNIT_TRUCK", 0),
                    ("COMBINATION_UNIT_TRUCK", 0),
                )
            ),
        }

        exp_intersect_south_data = {
            PdfCardinalPoint.WEST: OrderedDict(
                (
                    ("CAR", 51),
                    ("BICYCLE", 9),
                    ("MOTORBIKE", 0),
                    ("CAR_W_TRAILER", 1),
                    ("TRANSPORTER_W_WINDOW", 3),
                    ("TRANSPORTER_WO_WINDOW", 3),
                    ("TRUCK", 0),
                    ("TRUCK_W_TRAILER", 0),
                    ("SEMI_TRAILER_TRUCK", 0),
                    ("BUS", 0),
                    ("PASSENGER_CAR", 0),
                    ("LIGHT_TRUCK", 0),
                    ("SINGLE_UNIT_TRUCK", 0),
                    ("COMBINATION_UNIT_TRUCK", 0),
                )
            ),
            PdfCardinalPoint.NORTH: OrderedDict(
                (
                    ("CAR", 247),
                    ("BICYCLE", 0),
                    ("MOTORBIKE", 0),
                    ("CAR_W_TRAILER", 2),
                    ("TRANSPORTER_W_WINDOW", 17),
                    ("TRANSPORTER_WO_WINDOW", 8),
                    ("TRUCK", 1),
                    ("TRUCK_W_TRAILER", 5),
                    ("SEMI_TRAILER_TRUCK", 0),
                    ("BUS", 3),
                    ("PASSENGER_CAR", 0),
                    ("LIGHT_TRUCK", 0),
                    ("SINGLE_UNIT_TRUCK", 0),
                    ("COMBINATION_UNIT_TRUCK", 0),
                )
            ),
        }

        exp_intersect_west_data = {
            PdfCardinalPoint.EAST: OrderedDict(
                (
                    ("CAR", 160),
                    ("BICYCLE", 0),
                    ("MOTORBIKE", 6),
                    ("CAR_W_TRAILER", 2),
                    ("TRANSPORTER_W_WINDOW", 3),
                    ("TRANSPORTER_WO_WINDOW", 9),
                    ("TRUCK", 7),
                    ("TRUCK_W_TRAILER", 1),
                    ("SEMI_TRAILER_TRUCK", 0),
                    ("BUS", 0),
                    ("PASSENGER_CAR", 0),
                    ("LIGHT_TRUCK", 0),
                    ("SINGLE_UNIT_TRUCK", 0),
                    ("COMBINATION_UNIT_TRUCK", 0),
                )
            ),
            PdfCardinalPoint.NORTH: OrderedDict(
                (
                    ("CAR", 47),
                    ("BICYCLE", 0),
                    ("MOTORBIKE", 1),
                    ("CAR_W_TRAILER", 0),
                    ("TRANSPORTER_W_WINDOW", 1),
                    ("TRANSPORTER_WO_WINDOW", 2),
                    ("TRUCK", 1),
                    ("TRUCK_W_TRAILER", 0),
                    ("SEMI_TRAILER_TRUCK", 0),
                    ("BUS", 0),
                    ("PASSENGER_CAR", 0),
                    ("LIGHT_TRUCK", 0),
                    ("SINGLE_UNIT_TRUCK", 0),
                    ("COMBINATION_UNIT_TRUCK", 0),
                )
            ),
            PdfCardinalPoint.SOUTH: OrderedDict(
                (
                    ("CAR", 60),
                    ("BICYCLE", 9),
                    ("MOTORBIKE", 2),
                    ("CAR_W_TRAILER", 0),
                    ("TRANSPORTER_W_WINDOW", 2),
                    ("TRANSPORTER_WO_WINDOW", 1),
                    ("TRUCK", 1),
                    ("TRUCK_W_TRAILER", 1),
                    ("SEMI_TRAILER_TRUCK", 0),
                    ("BUS", 0),
                    ("PASSENGER_CAR", 0),
                    ("LIGHT_TRUCK", 0),
                    ("SINGLE_UNIT_TRUCK", 0),
                    ("COMBINATION_UNIT_TRUCK", 0),
                )
            ),
        }

        heading_suffix = "Vehicles"

        self.assertListEqual(
            pages,
            [
                IntersectionDiagramPage(
                    exp_intersect_data,
                    alt_direction_names,
                    heading_text=f"Overview Intersection Diagram - {heading_suffix}",
                ),
                SingleOriginIntersectionVehicleClassesDiagramPage(
                    PdfCardinalPoint.EAST,
                    exp_intersect_east_data,
                    exp_intersect_data[PdfCardinalPoint.EAST],
                    alt_direction_names,
                    heading_text=f"Intersection Diagram - {heading_suffix}",
                ),
                SingleOriginIntersectionVehicleClassesDiagramPage(
                    PdfCardinalPoint.NORTH,
                    exp_intersect_north_data,
                    exp_intersect_data[PdfCardinalPoint.NORTH],
                    alt_direction_names,
                    heading_text=f"Intersection Diagram - {heading_suffix}",
                ),
                SingleOriginIntersectionVehicleClassesDiagramPage(
                    PdfCardinalPoint.SOUTH,
                    exp_intersect_south_data,
                    exp_intersect_data[PdfCardinalPoint.SOUTH],
                    alt_direction_names,
                    heading_text=f"Intersection Diagram - {heading_suffix}",
                ),
                SingleOriginIntersectionVehicleClassesDiagramPage(
                    PdfCardinalPoint.WEST,
                    exp_intersect_west_data,
                    exp_intersect_data[PdfCardinalPoint.WEST],
                    alt_direction_names,
                    heading_text=f"Intersection Diagram - {heading_suffix}",
                ),
            ],
        )

        page: BaseIntersectionDiagramPage
        for page in pages:
            for direction_name_key in page.direction_names:
                self.assertIsInstance(direction_name_key, PdfCardinalPoint)

    def test_origin_time_vehicle_class_diagram_pages_creation(self):
        """test the creation of origin time vehicle class diagram pages
        from a query set"""
        measurement = ArgosMeasurement.objects.get(id=1)

        alt_direction_names = {
            PdfCardinalPoint.NORTH: "Milkyway",
            PdfCardinalPoint.SOUTH: "Andromeda I",
            PdfCardinalPoint.EAST: "Triangulum",
            PdfCardinalPoint.WEST: "Recticulum II",
        }

        creator = OriginTimeVehicleClassDiagramPagesCreator(
            measurement.analyze(),
            direction_names=alt_direction_names,
            configuration=ReportConfiguration(
                timezone=pytz.timezone("Europe/Vienna"),
                period=(
                    datetime.datetime(2018, 9, 27, 14, 15, tzinfo=pytz.UTC),
                    datetime.datetime(2018, 9, 27, 15, tzinfo=pytz.UTC),
                ),
            ),
        )

        pages = creator.get_report_pages()

        exp_vehicle_classes = tuple(VehicleClasses.all_without_groups)
        exp_vehicle_classes_in_pages = [
            vc
            for vc in exp_vehicle_classes
            # Filter pedestrian
            if vc not in (VehicleClasses.PEDESTRIAN,)
        ]
        exp_vehicle_classes_names = tuple(
            VEHICLE_CLASS_STR_MAP[vc] for vc in exp_vehicle_classes_in_pages
        )
        exp_timestamps = (
            datetime.datetime(2018, 9, 27, 14, 15, tzinfo=pytz.UTC),
            datetime.datetime(2018, 9, 27, 14, 30, tzinfo=pytz.UTC),
            datetime.datetime(2018, 9, 27, 14, 45, tzinfo=pytz.UTC),
            datetime.datetime(2018, 9, 27, 15, tzinfo=pytz.UTC),
        )
        exp_series_east = (
            (63, 80, 82, 46),
            (3, 0, 1, 1),
            (1, 5, 0, 0),
            (0, 2, 2, 0),
            (3, 1, 1, 3),
            (5, 2, 4, 2),
            (2, 4, 0, 3),
            (1, 1, 0, 0),
            (0, 0, 0, 0),
            (0, 1, 1, 0),
            (0, 0, 0, 0),
            (0, 0, 0, 0),
            (0, 0, 0, 0),
            (0, 0, 0, 0),
        )
        exp_series_north = (
            (87, 108, 105, 58),
            (3, 5, 1, 2),
            (1, 0, 0, 0),
            (0, 1, 0, 0),
            (6, 2, 1, 3),
            (5, 4, 11, 0),
            (0, 3, 4, 2),
            (2, 7, 2, 1),
            (0, 0, 0, 0),
            (1, 1, 2, 0),
            (0, 0, 0, 0),
            (0, 0, 0, 0),
            (0, 0, 0, 0),
            (0, 0, 0, 0),
        )
        exp_series_south = (
            (64, 77, 88, 50),
            (6, 2, 0, 1),
            (0, 0, 0, 0),
            (1, 1, 0, 0),
            (4, 5, 3, 4),
            (0, 5, 3, 1),
            (0, 0, 1, 0),
            (0, 3, 0, 2),
            (0, 0, 0, 0),
            (1, 0, 1, 1),
            (0, 0, 0, 0),
            (0, 0, 0, 0),
            (0, 0, 0, 0),
            (0, 0, 0, 0),
        )
        exp_series_west = (
            (72, 84, 48, 42),
            (1, 3, 2, 1),
            (1, 4, 3, 1),
            (0, 0, 1, 0),
            (1, 2, 2, 0),
            (4, 2, 2, 3),
            (1, 1, 5, 2),
            (2, 0, 0, 0),
            (0, 0, 0, 0),
            (0, 0, 0, 0),
            (0, 0, 0, 0),
            (0, 0, 0, 0),
            (0, 0, 0, 0),
            (0, 0, 0, 0),
        )
        exp_pages = [
            VehicleClassesTimeDiagramPage(
                VehicleClassesTimeDiagramData(
                    alt_direction_names[PdfCardinalPoint.EAST],
                    exp_timestamps,
                    exp_series_east,
                    exp_vehicle_classes_in_pages,
                    exp_vehicle_classes_names,
                    data_total=sum(itertools.chain(*exp_series_east)),
                ),
                VehicleClassesTimeDiagramData(
                    alt_direction_names[PdfCardinalPoint.NORTH],
                    exp_timestamps,
                    exp_series_north,
                    exp_vehicle_classes_in_pages,
                    exp_vehicle_classes_names,
                    data_total=sum(itertools.chain(*exp_series_north)),
                ),
                VehicleClassesTimeDiagramData(
                    alt_direction_names[PdfCardinalPoint.SOUTH],
                    exp_timestamps,
                    exp_series_south,
                    exp_vehicle_classes_in_pages,
                    exp_vehicle_classes_names,
                    data_total=sum(itertools.chain(*exp_series_south)),
                ),
                y_axis_max_value=131,
                title_prefix="Vehicle",
            ),
            VehicleClassesTimeDiagramPage(
                VehicleClassesTimeDiagramData(
                    alt_direction_names[PdfCardinalPoint.WEST],
                    exp_timestamps,
                    exp_series_west,
                    exp_vehicle_classes_in_pages,
                    exp_vehicle_classes_names,
                    data_total=sum(itertools.chain(*exp_series_west)),
                ),
                y_axis_max_value=131,
                title_prefix="Vehicle",
            ),
        ]

        self.assertEqual(
            pages,
            exp_pages,
        )


class MeasurementXlsReporterTests(TestCase):
    """test cases for the measurement XLS reporting"""

    maxDiff = None

    def setUp(self):
        # self.flush_daily_summary_from_db()
        call_command("load_data", "measurement.json", verbosity=0)
        self.measurement = ArgosMeasurement.objects.get(id=1)
        self.alt_direction_names = {
            XlsCardinalPoint.NORTH: "Milkyway",
            XlsCardinalPoint.SOUTH: "Andromeda I",
            XlsCardinalPoint.WEST: "Triangulum",
            XlsCardinalPoint.EAST: "Recticulum II",
        }
        self.vehicle_classes = sorted(VehicleClasses.europe_without_groups)
        self.vehicle_classes_names = {
            vc: str(VEHICLE_CLASS_STR_MAP[vc])
            for vc in VehicleClasses.europe_without_groups
        }
        self.time_range = pd.date_range(
            pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
            pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"),
            freq="10Min",
        )
        self.configuration = ReportConfiguration(
            timezone=pytz.timezone("Europe/Vienna"),
            period=(
                self.measurement.data_start,
                self.measurement.data_end,
            ),
            vehicle_classes=self.vehicle_classes,
        )

    # TODO: temporary disable to allow deployment. Reactivate!
    def test_raw_data_sheets_creation(self):
        """test the creation of the raw data sheet from query set"""

        creator = RawDataWorksheetCreator(
            self.measurement.analyze(),
            direction_names=self.alt_direction_names,
            configuration=self.configuration,
        )
        exp_data = {
            (
                pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
                "E",
                "N",
                "BICYCLE",
            ): 2,
            (pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"), "E", "N", "CAR"): 21,
            (
                pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
                "E",
                "N",
                "TRANSPORTER_WO_WINDOW",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
                "E",
                "N",
                "TRANSPORTER_W_WINDOW",
            ): 1,
            (pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"), "E", "N", "TRUCK"): 1,
            (pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"), "E", "S", "CAR"): 3,
            (pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"), "E", "W", "CAR"): 27,
            (
                pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
                "E",
                "W",
                "MOTORBIKE",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
                "E",
                "W",
                "TRANSPORTER_WO_WINDOW",
            ): 2,
            (
                pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
                "N",
                "E",
                "BICYCLE",
            ): 1,
            (pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"), "N", "E", "CAR"): 21,
            (
                pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
                "N",
                "E",
                "TRANSPORTER_WO_WINDOW",
            ): 2,
            (pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"), "N", "E", "TRUCK"): 1,
            (pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"), "N", "S", "BUS"): 1,
            (pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"), "N", "S", "CAR"): 34,
            (
                pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
                "N",
                "S",
                "CAR_W_TRAILER",
            ): 3,
            (
                pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
                "N",
                "S",
                "TRANSPORTER_WO_WINDOW",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
                "N",
                "S",
                "TRANSPORTER_W_WINDOW",
            ): 4,
            (
                pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
                "N",
                "W",
                "BICYCLE",
            ): 1,
            (pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"), "S", "N", "CAR"): 28,
            (
                pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
                "S",
                "N",
                "CAR_W_TRAILER",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
                "S",
                "N",
                "TRANSPORTER_WO_WINDOW",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
                "S",
                "N",
                "TRANSPORTER_W_WINDOW",
            ): 3,
            (
                pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
                "S",
                "W",
                "BICYCLE",
            ): 1,
            (pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"), "S", "W", "CAR"): 7,
            (
                pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
                "S",
                "W",
                "TRANSPORTER_WO_WINDOW",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
                "S",
                "W",
                "TRANSPORTER_W_WINDOW",
            ): 2,
            (pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"), "W", "E", "CAR"): 26,
            (
                pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
                "W",
                "E",
                "CAR_W_TRAILER",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
                "W",
                "E",
                "TRANSPORTER_WO_WINDOW",
            ): 2,
            (pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"), "W", "E", "TRUCK"): 1,
            (pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"), "W", "N", "CAR"): 7,
            (
                pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
                "W",
                "N",
                "TRANSPORTER_WO_WINDOW",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
                "W",
                "S",
                "BICYCLE",
            ): 2,
            (pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"), "W", "S", "CAR"): 13,
            (
                pd.Timestamp("2018-09-27 14:10:00+0000", tz="UTC"),
                "W",
                "S",
                "TRANSPORTER_W_WINDOW",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"),
                "E",
                "N",
                "BICYCLE",
            ): 1,
            (pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"), "E", "N", "CAR"): 17,
            (
                pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"),
                "E",
                "N",
                "TRUCK_W_TRAILER",
            ): 1,
            (pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"), "E", "S", "CAR"): 3,
            (
                pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"),
                "E",
                "S",
                "TRANSPORTER_WO_WINDOW",
            ): 1,
            (pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"), "E", "W", "CAR"): 17,
            (
                pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"),
                "E",
                "W",
                "TRANSPORTER_WO_WINDOW",
            ): 2,
            (
                pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"),
                "E",
                "W",
                "TRANSPORTER_W_WINDOW",
            ): 2,
            (pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"), "E", "W", "TRUCK"): 1,
            (
                pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"),
                "N",
                "E",
                "BICYCLE",
            ): 2,
            (pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"), "N", "E", "CAR"): 24,
            (
                pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"),
                "N",
                "E",
                "MOTORBIKE",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"),
                "N",
                "E",
                "TRANSPORTER_WO_WINDOW",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"),
                "N",
                "E",
                "TRANSPORTER_W_WINDOW",
            ): 2,
            (
                pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"),
                "N",
                "E",
                "TRUCK_W_TRAILER",
            ): 1,
            (pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"), "N", "S", "CAR"): 39,
            (
                pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"),
                "N",
                "S",
                "TRANSPORTER_WO_WINDOW",
            ): 2,
            (
                pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"),
                "N",
                "S",
                "TRANSPORTER_W_WINDOW",
            ): 2,
            (
                pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"),
                "N",
                "S",
                "TRUCK_W_TRAILER",
            ): 1,
            (pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"), "S", "N", "BUS"): 1,
            (pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"), "S", "N", "CAR"): 35,
            (
                pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"),
                "S",
                "N",
                "TRANSPORTER_W_WINDOW",
            ): 3,
            (
                pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"),
                "S",
                "W",
                "BICYCLE",
            ): 5,
            (pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"), "S", "W", "CAR"): 13,
            (
                pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"),
                "S",
                "W",
                "CAR_W_TRAILER",
            ): 1,
            (pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"), "W", "E", "CAR"): 34,
            (
                pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"),
                "W",
                "E",
                "MOTORBIKE",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"),
                "W",
                "E",
                "TRANSPORTER_WO_WINDOW",
            ): 2,
            (
                pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"),
                "W",
                "E",
                "TRUCK_W_TRAILER",
            ): 1,
            (pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"), "W", "N", "CAR"): 5,
            (
                pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"),
                "W",
                "S",
                "BICYCLE",
            ): 1,
            (pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"), "W", "S", "CAR"): 8,
            (
                pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"),
                "W",
                "S",
                "TRANSPORTER_W_WINDOW",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:20:00+0000", tz="UTC"),
                "W",
                "S",
                "TRUCK_W_TRAILER",
            ): 1,
            (pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"), "E", "N", "CAR"): 30,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "E",
                "N",
                "CAR_W_TRAILER",
            ): 2,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "E",
                "N",
                "TRANSPORTER_W_WINDOW",
            ): 1,
            (pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"), "E", "N", "TRUCK"): 3,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "E",
                "N",
                "TRUCK_W_TRAILER",
            ): 1,
            (pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"), "E", "S", "BUS"): 1,
            (pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"), "E", "S", "CAR"): 7,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "E",
                "S",
                "MOTORBIKE",
            ): 1,
            (pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"), "E", "W", "CAR"): 22,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "E",
                "W",
                "MOTORBIKE",
            ): 3,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "E",
                "W",
                "TRANSPORTER_WO_WINDOW",
            ): 2,
            (pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"), "E", "W", "TRUCK"): 1,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "N",
                "E",
                "BICYCLE",
            ): 3,
            (pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"), "N", "E", "CAR"): 26,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "N",
                "E",
                "CAR_W_TRAILER",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "N",
                "E",
                "TRANSPORTER_WO_WINDOW",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "N",
                "E",
                "TRUCK_W_TRAILER",
            ): 2,
            (pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"), "N", "S", "BUS"): 1,
            (pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"), "N", "S", "CAR"): 46,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "N",
                "S",
                "TRANSPORTER_WO_WINDOW",
            ): 2,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "N",
                "S",
                "TRANSPORTER_W_WINDOW",
            ): 2,
            (pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"), "N", "S", "TRUCK"): 1,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "N",
                "S",
                "TRUCK_W_TRAILER",
            ): 1,
            (pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"), "N", "W", "CAR"): 2,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "N",
                "W",
                "TRANSPORTER_WO_WINDOW",
            ): 1,
            (pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"), "S", "N", "CAR"): 45,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "S",
                "N",
                "CAR_W_TRAILER",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "S",
                "N",
                "TRANSPORTER_WO_WINDOW",
            ): 3,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "S",
                "N",
                "TRANSPORTER_W_WINDOW",
            ): 5,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "S",
                "N",
                "TRUCK_W_TRAILER",
            ): 2,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "S",
                "W",
                "BICYCLE",
            ): 2,
            (pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"), "S", "W", "CAR"): 6,
            (pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"), "W", "E", "CAR"): 39,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "W",
                "E",
                "MOTORBIKE",
            ): 2,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "W",
                "E",
                "TRANSPORTER_WO_WINDOW",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "W",
                "E",
                "TRANSPORTER_W_WINDOW",
            ): 2,
            (pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"), "W", "E", "TRUCK"): 1,
            (pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"), "W", "N", "CAR"): 6,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "W",
                "N",
                "TRANSPORTER_WO_WINDOW",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "W",
                "S",
                "BICYCLE",
            ): 1,
            (pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"), "W", "S", "CAR"): 12,
            (
                pd.Timestamp("2018-09-27 14:30:00+0000", tz="UTC"),
                "W",
                "S",
                "MOTORBIKE",
            ): 1,
            (pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"), "E", "N", "CAR"): 18,
            (pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"), "E", "S", "CAR"): 5,
            (pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"), "E", "W", "CAR"): 31,
            (
                pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"),
                "E",
                "W",
                "CAR_W_TRAILER",
            ): 2,
            (
                pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"),
                "E",
                "W",
                "MOTORBIKE",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"),
                "E",
                "W",
                "TRANSPORTER_WO_WINDOW",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"),
                "N",
                "E",
                "BICYCLE",
            ): 2,
            (pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"), "N", "E", "CAR"): 31,
            (
                pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"),
                "N",
                "E",
                "TRANSPORTER_WO_WINDOW",
            ): 3,
            (pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"), "N", "E", "TRUCK"): 2,
            (
                pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"),
                "N",
                "E",
                "TRUCK_W_TRAILER",
            ): 2,
            (pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"), "N", "S", "CAR"): 49,
            (
                pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"),
                "N",
                "S",
                "TRANSPORTER_WO_WINDOW",
            ): 1,
            (pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"), "N", "S", "TRUCK"): 2,
            (
                pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"),
                "N",
                "S",
                "TRUCK_W_TRAILER",
            ): 3,
            (pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"), "N", "W", "CAR"): 1,
            (pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"), "S", "N", "BUS"): 1,
            (pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"), "S", "N", "CAR"): 57,
            (
                pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"),
                "S",
                "N",
                "TRANSPORTER_WO_WINDOW",
            ): 2,
            (
                pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"),
                "S",
                "N",
                "TRANSPORTER_W_WINDOW",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"),
                "S",
                "N",
                "TRUCK_W_TRAILER",
            ): 1,
            (pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"), "S", "W", "CAR"): 12,
            (
                pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"),
                "S",
                "W",
                "TRANSPORTER_WO_WINDOW",
            ): 1,
            (pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"), "W", "E", "CAR"): 24,
            (
                pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"),
                "W",
                "E",
                "MOTORBIKE",
            ): 2,
            (pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"), "W", "E", "TRUCK"): 1,
            (pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"), "W", "N", "CAR"): 12,
            (
                pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"),
                "W",
                "S",
                "BICYCLE",
            ): 4,
            (pd.Timestamp("2018-09-27 14:40:00+0000", tz="UTC"), "W", "S", "CAR"): 10,
            (
                pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"),
                "E",
                "N",
                "BICYCLE",
            ): 1,
            (pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"), "E", "N", "CAR"): 19,
            (
                pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"),
                "E",
                "N",
                "TRANSPORTER_WO_WINDOW",
            ): 2,
            (pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"), "E", "S", "BUS"): 1,
            (pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"), "E", "S", "CAR"): 7,
            (
                pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"),
                "E",
                "S",
                "TRANSPORTER_WO_WINDOW",
            ): 1,
            (pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"), "E", "W", "CAR"): 23,
            (
                pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"),
                "E",
                "W",
                "TRANSPORTER_W_WINDOW",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"),
                "N",
                "E",
                "BICYCLE",
            ): 1,
            (pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"), "N", "E", "CAR"): 14,
            (
                pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"),
                "N",
                "E",
                "TRANSPORTER_WO_WINDOW",
            ): 2,
            (
                pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"),
                "N",
                "E",
                "TRANSPORTER_W_WINDOW",
            ): 1,
            (pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"), "N", "E", "TRUCK"): 1,
            (
                pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"),
                "N",
                "E",
                "TRUCK_W_TRAILER",
            ): 1,
            (pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"), "N", "S", "BUS"): 2,
            (pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"), "N", "S", "CAR"): 44,
            (
                pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"),
                "N",
                "S",
                "TRANSPORTER_WO_WINDOW",
            ): 5,
            (pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"), "N", "S", "TRUCK"): 1,
            (pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"), "S", "N", "CAR"): 38,
            (
                pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"),
                "S",
                "N",
                "TRANSPORTER_WO_WINDOW",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"),
                "S",
                "N",
                "TRANSPORTER_W_WINDOW",
            ): 1,
            (pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"), "S", "N", "TRUCK"): 1,
            (pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"), "S", "W", "CAR"): 7,
            (
                pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"),
                "S",
                "W",
                "TRANSPORTER_WO_WINDOW",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"),
                "S",
                "W",
                "TRANSPORTER_W_WINDOW",
            ): 1,
            (pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"), "W", "E", "CAR"): 18,
            (
                pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"),
                "W",
                "E",
                "CAR_W_TRAILER",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"),
                "W",
                "E",
                "TRANSPORTER_WO_WINDOW",
            ): 2,
            (
                pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"),
                "W",
                "E",
                "TRANSPORTER_W_WINDOW",
            ): 1,
            (pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"), "W", "E", "TRUCK"): 3,
            (pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"), "W", "N", "CAR"): 6,
            (
                pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"),
                "W",
                "N",
                "MOTORBIKE",
            ): 1,
            (
                pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"),
                "W",
                "N",
                "TRANSPORTER_W_WINDOW",
            ): 1,
            (pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"), "W", "N", "TRUCK"): 1,
            (pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"), "W", "S", "CAR"): 5,
            (
                pd.Timestamp("2018-09-27 14:50:00+0000", tz="UTC"),
                "W",
                "S",
                "MOTORBIKE",
            ): 1,
            (
                pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"),
                "E",
                "N",
                "BICYCLE",
            ): 1,
            (pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"), "E", "N", "CAR"): 24,
            (
                pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"),
                "E",
                "N",
                "TRANSPORTER_W_WINDOW",
            ): 2,
            (pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"), "E", "N", "TRUCK"): 2,
            (pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"), "E", "S", "CAR"): 4,
            (pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"), "E", "W", "CAR"): 18,
            (
                pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"),
                "E",
                "W",
                "TRANSPORTER_WO_WINDOW",
            ): 2,
            (
                pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"),
                "E",
                "W",
                "TRANSPORTER_W_WINDOW",
            ): 1,
            (pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"), "E", "W", "TRUCK"): 1,
            (
                pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"),
                "N",
                "E",
                "BICYCLE",
            ): 2,
            (pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"), "N", "E", "CAR"): 20,
            (pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"), "N", "E", "TRUCK"): 1,
            (pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"), "N", "S", "CAR"): 38,
            (
                pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"),
                "N",
                "S",
                "TRANSPORTER_W_WINDOW",
            ): 3,
            (pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"), "N", "S", "TRUCK"): 1,
            (
                pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"),
                "N",
                "S",
                "TRUCK_W_TRAILER",
            ): 1,
            (pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"), "S", "N", "BUS"): 1,
            (pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"), "S", "N", "CAR"): 44,
            (
                pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"),
                "S",
                "N",
                "TRANSPORTER_WO_WINDOW",
            ): 1,
            (
                pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"),
                "S",
                "N",
                "TRANSPORTER_W_WINDOW",
            ): 4,
            (
                pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"),
                "S",
                "N",
                "TRUCK_W_TRAILER",
            ): 2,
            (
                pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"),
                "S",
                "W",
                "BICYCLE",
            ): 1,
            (pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"), "S", "W", "CAR"): 6,
            (pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"), "W", "E", "CAR"): 19,
            (
                pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"),
                "W",
                "E",
                "MOTORBIKE",
            ): 1,
            (
                pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"),
                "W",
                "E",
                "TRANSPORTER_WO_WINDOW",
            ): 2,
            (pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"), "W", "E", "TRUCK"): 1,
            (pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"), "W", "N", "CAR"): 11,
            (
                pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"),
                "W",
                "S",
                "BICYCLE",
            ): 1,
            (pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"), "W", "S", "CAR"): 12,
            (
                pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"),
                "W",
                "S",
                "TRANSPORTER_WO_WINDOW",
            ): 1,
            (pd.Timestamp("2018-09-27 15:00:00+0000", tz="UTC"), "W", "S", "TRUCK"): 1,
        }

        sheets = creator.get_report_sheets()
        self.assertEqual(
            sheets,
            [
                RawDataWorksheet(
                    self.alt_direction_names,
                    self.time_range,
                    self.vehicle_classes,
                    self.vehicle_classes_names,
                    exp_data,
                    direction_names_by_vehicle_class={VehicleClasses.PEDESTRIAN: {}},
                )
            ],
        )

        sheet: RawDataWorksheet
        for sheet in sheets:
            for direction_name_key in sheet.default_direction_names:
                self.assertIsInstance(direction_name_key, XlsCardinalPoint)

    def test_odm_time_series_sheets_creation(self):
        """test the creation of the ODM time series sheets from a query set"""
        creator = OdmTimeSeriesWorksheetCreator(
            self.measurement.analyze(),
            direction_names=self.alt_direction_names,
            configuration=self.configuration,
        )

        sheets = creator.get_report_sheets()

        self.assertEqual(
            sheets,
            [
                OdmTimeSeriesWorksheet("Bicycle", self.alt_direction_names, mock.ANY),
                OdmTimeSeriesWorksheet("Bus", self.alt_direction_names, mock.ANY),
                OdmTimeSeriesWorksheet(
                    "Car",
                    self.alt_direction_names,
                    [
                        (
                            datetime.datetime(2018, 9, 27, 14, 10, tzinfo=pytz.utc),
                            {
                                ("N", "N"): 0,
                                ("N", "S"): 34,
                                ("N", "W"): 0,
                                ("N", "E"): 21,
                                ("S", "N"): 28,
                                ("S", "S"): 0,
                                ("S", "W"): 7,
                                ("S", "E"): 0,
                                ("W", "N"): 7,
                                ("W", "S"): 13,
                                ("W", "W"): 0,
                                ("W", "E"): 26,
                                ("E", "N"): 21,
                                ("E", "S"): 3,
                                ("E", "W"): 27,
                                ("E", "E"): 0,
                            },
                        ),
                        (
                            datetime.datetime(2018, 9, 27, 14, 20, tzinfo=pytz.utc),
                            {
                                ("N", "N"): 0,
                                ("N", "S"): 39,
                                ("N", "W"): 0,
                                ("N", "E"): 24,
                                ("S", "N"): 35,
                                ("S", "S"): 0,
                                ("S", "W"): 13,
                                ("S", "E"): 0,
                                ("W", "N"): 5,
                                ("W", "S"): 8,
                                ("W", "W"): 0,
                                ("W", "E"): 34,
                                ("E", "N"): 17,
                                ("E", "S"): 3,
                                ("E", "W"): 17,
                                ("E", "E"): 0,
                            },
                        ),
                        (
                            datetime.datetime(2018, 9, 27, 14, 30, tzinfo=pytz.utc),
                            {
                                ("N", "N"): 0,
                                ("N", "S"): 46,
                                ("N", "W"): 2,
                                ("N", "E"): 26,
                                ("S", "N"): 45,
                                ("S", "S"): 0,
                                ("S", "W"): 6,
                                ("S", "E"): 0,
                                ("W", "N"): 6,
                                ("W", "S"): 12,
                                ("W", "W"): 0,
                                ("W", "E"): 39,
                                ("E", "N"): 30,
                                ("E", "S"): 7,
                                ("E", "W"): 22,
                                ("E", "E"): 0,
                            },
                        ),
                        (
                            datetime.datetime(2018, 9, 27, 14, 40, tzinfo=pytz.utc),
                            {
                                ("N", "N"): 0,
                                ("N", "S"): 49,
                                ("N", "W"): 1,
                                ("N", "E"): 31,
                                ("S", "N"): 57,
                                ("S", "S"): 0,
                                ("S", "W"): 12,
                                ("S", "E"): 0,
                                ("W", "N"): 12,
                                ("W", "S"): 10,
                                ("W", "W"): 0,
                                ("W", "E"): 24,
                                ("E", "N"): 18,
                                ("E", "S"): 5,
                                ("E", "W"): 31,
                                ("E", "E"): 0,
                            },
                        ),
                        (
                            datetime.datetime(2018, 9, 27, 14, 50, tzinfo=pytz.utc),
                            {
                                ("N", "N"): 0,
                                ("N", "S"): 44,
                                ("N", "W"): 0,
                                ("N", "E"): 14,
                                ("S", "N"): 38,
                                ("S", "S"): 0,
                                ("S", "W"): 7,
                                ("S", "E"): 0,
                                ("W", "N"): 6,
                                ("W", "S"): 5,
                                ("W", "W"): 0,
                                ("W", "E"): 18,
                                ("E", "N"): 19,
                                ("E", "S"): 7,
                                ("E", "W"): 23,
                                ("E", "E"): 0,
                            },
                        ),
                        (
                            datetime.datetime(2018, 9, 27, 15, tzinfo=pytz.utc),
                            {
                                ("N", "N"): 0,
                                ("N", "S"): 38,
                                ("N", "W"): 0,
                                ("N", "E"): 20,
                                ("S", "N"): 44,
                                ("S", "S"): 0,
                                ("S", "W"): 6,
                                ("S", "E"): 0,
                                ("W", "N"): 11,
                                ("W", "S"): 12,
                                ("W", "W"): 0,
                                ("W", "E"): 19,
                                ("E", "N"): 24,
                                ("E", "S"): 4,
                                ("E", "W"): 18,
                                ("E", "E"): 0,
                            },
                        ),
                    ],
                ),
                OdmTimeSeriesWorksheet(
                    "Car with trailer", self.alt_direction_names, mock.ANY
                ),
                OdmTimeSeriesWorksheet("Motorbike", self.alt_direction_names, mock.ANY),
                OdmTimeSeriesWorksheet(
                    "Pedestrian",
                    {},
                    mock.ANY,
                    u_turn_allowed=False,
                    order_destination_by=OrderBy.NAME,
                    label_destination_by=LabelBy.NAME,
                    order_origin_by=OrderBy.NAME,
                ),
                OdmTimeSeriesWorksheet(
                    "Semi trailer truck", self.alt_direction_names, mock.ANY
                ),
                OdmTimeSeriesWorksheet(
                    "Transporter without window", self.alt_direction_names, mock.ANY
                ),
                OdmTimeSeriesWorksheet(
                    "Transporter with window", self.alt_direction_names, mock.ANY
                ),
                OdmTimeSeriesWorksheet("Truck", self.alt_direction_names, mock.ANY),
                OdmTimeSeriesWorksheet(
                    "Truck with trailer", self.alt_direction_names, mock.ANY
                ),
                OdmTimeSeriesWorksheet(
                    "Total volume vehicle bins",
                    self.alt_direction_names,
                    [
                        (
                            datetime.datetime(2018, 9, 27, 14, 10, tzinfo=pytz.utc),
                            {
                                ("N", "N"): 0,
                                ("N", "S"): 43,
                                ("N", "W"): 0,
                                ("N", "E"): 24,
                                ("S", "N"): 33,
                                ("S", "S"): 0,
                                ("S", "W"): 10,
                                ("S", "E"): 0,
                                ("W", "N"): 8,
                                ("W", "S"): 14,
                                ("W", "W"): 0,
                                ("W", "E"): 30,
                                ("E", "N"): 24,
                                ("E", "S"): 3,
                                ("E", "W"): 30,
                                ("E", "E"): 0,
                            },
                        ),
                        (
                            datetime.datetime(2018, 9, 27, 14, 20, tzinfo=pytz.utc),
                            {
                                ("N", "N"): 0,
                                ("N", "S"): 44,
                                ("N", "W"): 0,
                                ("N", "E"): 29,
                                ("S", "N"): 39,
                                ("S", "S"): 0,
                                ("S", "W"): 14,
                                ("S", "E"): 0,
                                ("W", "N"): 5,
                                ("W", "S"): 10,
                                ("W", "W"): 0,
                                ("W", "E"): 38,
                                ("E", "N"): 18,
                                ("E", "S"): 4,
                                ("E", "W"): 22,
                                ("E", "E"): 0,
                            },
                        ),
                        (
                            datetime.datetime(2018, 9, 27, 14, 30, tzinfo=pytz.utc),
                            {
                                ("N", "N"): 0,
                                ("N", "S"): 53,
                                ("N", "W"): 3,
                                ("N", "E"): 30,
                                ("S", "N"): 56,
                                ("S", "S"): 0,
                                ("S", "W"): 6,
                                ("S", "E"): 0,
                                ("W", "N"): 7,
                                ("W", "S"): 13,
                                ("W", "W"): 0,
                                ("W", "E"): 45,
                                ("E", "N"): 37,
                                ("E", "S"): 9,
                                ("E", "W"): 28,
                                ("E", "E"): 0,
                            },
                        ),
                        (
                            datetime.datetime(2018, 9, 27, 14, 40, tzinfo=pytz.utc),
                            {
                                ("N", "N"): 0,
                                ("N", "S"): 55,
                                ("N", "W"): 1,
                                ("N", "E"): 38,
                                ("S", "N"): 62,
                                ("S", "S"): 0,
                                ("S", "W"): 13,
                                ("S", "E"): 0,
                                ("W", "N"): 12,
                                ("W", "S"): 10,
                                ("W", "W"): 0,
                                ("W", "E"): 27,
                                ("E", "N"): 18,
                                ("E", "S"): 5,
                                ("E", "W"): 35,
                                ("E", "E"): 0,
                            },
                        ),
                        (
                            datetime.datetime(2018, 9, 27, 14, 50, tzinfo=pytz.utc),
                            {
                                ("N", "N"): 0,
                                ("N", "S"): 52,
                                ("N", "W"): 0,
                                ("N", "E"): 19,
                                ("S", "N"): 41,
                                ("S", "S"): 0,
                                ("S", "W"): 9,
                                ("S", "E"): 0,
                                ("W", "N"): 9,
                                ("W", "S"): 6,
                                ("W", "W"): 0,
                                ("W", "E"): 25,
                                ("E", "N"): 21,
                                ("E", "S"): 9,
                                ("E", "W"): 24,
                                ("E", "E"): 0,
                            },
                        ),
                        (
                            datetime.datetime(2018, 9, 27, 15, tzinfo=pytz.utc),
                            {
                                ("N", "N"): 0,
                                ("N", "S"): 43,
                                ("N", "W"): 0,
                                ("N", "E"): 21,
                                ("S", "N"): 52,
                                ("S", "S"): 0,
                                ("S", "W"): 6,
                                ("S", "E"): 0,
                                ("W", "N"): 11,
                                ("W", "S"): 14,
                                ("W", "W"): 0,
                                ("W", "E"): 23,
                                ("E", "N"): 28,
                                ("E", "S"): 4,
                                ("E", "W"): 22,
                                ("E", "E"): 0,
                            },
                        ),
                    ],
                    mock.ANY,
                    mock.ANY,
                    mock.ANY,
                    mock.ANY,
                    mock.ANY,
                ),
                OdmTimeSeriesWorksheet(
                    "Peak hour afternoon",
                    self.alt_direction_names,
                    [
                        (
                            datetime.datetime(2018, 9, 27, 14, 15, tzinfo=pytz.utc),
                            {
                                ("N", "N"): 0,
                                ("N", "S"): 62,
                                ("N", "W"): 0,
                                ("N", "E"): 40,
                                ("S", "N"): 51,
                                ("S", "S"): 0,
                                ("S", "W"): 19,
                                ("S", "E"): 0,
                                ("W", "N"): 11,
                                ("W", "S"): 16,
                                ("W", "W"): 0,
                                ("W", "E"): 54,
                                ("E", "N"): 31,
                                ("E", "S"): 4,
                                ("E", "W"): 40,
                                ("E", "E"): 0,
                            },
                        ),
                        (
                            datetime.datetime(2018, 9, 27, 14, 30, tzinfo=pytz.utc),
                            {
                                ("N", "N"): 0,
                                ("N", "S"): 71,
                                ("N", "W"): 4,
                                ("N", "E"): 51,
                                ("S", "N"): 78,
                                ("S", "S"): 0,
                                ("S", "W"): 13,
                                ("S", "E"): 0,
                                ("W", "N"): 14,
                                ("W", "S"): 18,
                                ("W", "W"): 0,
                                ("W", "E"): 61,
                                ("E", "N"): 42,
                                ("E", "S"): 10,
                                ("E", "W"): 44,
                                ("E", "E"): 0,
                            },
                        ),
                        (
                            datetime.datetime(2018, 9, 27, 14, 45, tzinfo=pytz.utc),
                            {
                                ("N", "N"): 0,
                                ("N", "S"): 89,
                                ("N", "W"): 0,
                                ("N", "E"): 36,
                                ("S", "N"): 81,
                                ("S", "S"): 0,
                                ("S", "W"): 15,
                                ("S", "E"): 0,
                                ("W", "N"): 14,
                                ("W", "S"): 11,
                                ("W", "W"): 0,
                                ("W", "E"): 36,
                                ("E", "N"): 34,
                                ("E", "S"): 13,
                                ("E", "W"): 43,
                                ("E", "E"): 0,
                            },
                        ),
                        (
                            datetime.datetime(2018, 9, 27, 15, tzinfo=pytz.utc),
                            {
                                ("N", "N"): 0,
                                ("N", "S"): 43,
                                ("N", "W"): 0,
                                ("N", "E"): 21,
                                ("S", "N"): 52,
                                ("S", "S"): 0,
                                ("S", "W"): 6,
                                ("S", "E"): 0,
                                ("W", "N"): 11,
                                ("W", "S"): 14,
                                ("W", "W"): 0,
                                ("W", "E"): 23,
                                ("E", "N"): 28,
                                ("E", "S"): 4,
                                ("E", "W"): 22,
                                ("E", "E"): 0,
                            },
                        ),
                    ],
                    grand_total={
                        ("N", "N"): 0,
                        ("N", "S"): 265,
                        ("N", "W"): 4,
                        ("N", "E"): 148,
                        ("S", "N"): 262,
                        ("S", "S"): 0,
                        ("S", "W"): 53,
                        ("S", "E"): 0,
                        ("W", "N"): 50,
                        ("W", "S"): 59,
                        ("W", "W"): 0,
                        ("W", "E"): 174,
                        ("E", "N"): 135,
                        ("E", "S"): 31,
                        ("E", "W"): 149,
                        ("E", "E"): 0,
                    },
                    vehicle_classes_total={
                        "Car": {
                            ("N", "N"): 0,
                            ("N", "S"): 230,
                            ("N", "W"): 3,
                            ("N", "E"): 125,
                            ("S", "N"): 230,
                            ("S", "S"): 0,
                            ("S", "W"): 49,
                            ("S", "E"): 0,
                            ("W", "N"): 45,
                            ("W", "S"): 53,
                            ("W", "W"): 0,
                            ("W", "E"): 148,
                            ("E", "N"): 119,
                            ("E", "S"): 26,
                            ("E", "W"): 126,
                            ("E", "E"): 0,
                        },
                        "Motorbike": {
                            ("N", "N"): 0,
                            ("N", "S"): 0,
                            ("N", "W"): 0,
                            ("N", "E"): 1,
                            ("S", "N"): 0,
                            ("S", "S"): 0,
                            ("S", "W"): 0,
                            ("S", "E"): 0,
                            ("W", "N"): 1,
                            ("W", "S"): 2,
                            ("W", "W"): 0,
                            ("W", "E"): 6,
                            ("E", "N"): 0,
                            ("E", "S"): 1,
                            ("E", "W"): 5,
                            ("E", "E"): 0,
                        },
                        "Car with trailer": {
                            ("N", "N"): 0,
                            ("N", "S"): 0,
                            ("N", "W"): 0,
                            ("N", "E"): 1,
                            ("S", "N"): 1,
                            ("S", "S"): 0,
                            ("S", "W"): 1,
                            ("S", "E"): 0,
                            ("W", "N"): 0,
                            ("W", "S"): 0,
                            ("W", "W"): 0,
                            ("W", "E"): 1,
                            ("E", "N"): 2,
                            ("E", "S"): 0,
                            ("E", "W"): 2,
                            ("E", "E"): 0,
                        },
                        "Transporter with window": {
                            ("N", "N"): 0,
                            ("N", "S"): 9,
                            ("N", "W"): 0,
                            ("N", "E"): 3,
                            ("S", "N"): 15,
                            ("S", "S"): 0,
                            ("S", "W"): 1,
                            ("S", "E"): 0,
                            ("W", "N"): 1,
                            ("W", "S"): 1,
                            ("W", "W"): 0,
                            ("W", "E"): 3,
                            ("E", "N"): 4,
                            ("E", "S"): 0,
                            ("E", "W"): 4,
                            ("E", "E"): 0,
                        },
                        "Transporter without window": {
                            ("N", "N"): 0,
                            ("N", "S"): 11,
                            ("N", "W"): 1,
                            ("N", "E"): 8,
                            ("S", "N"): 7,
                            ("S", "S"): 0,
                            ("S", "W"): 2,
                            ("S", "E"): 0,
                            ("W", "N"): 2,
                            ("W", "S"): 1,
                            ("W", "W"): 0,
                            ("W", "E"): 8,
                            ("E", "N"): 2,
                            ("E", "S"): 2,
                            ("E", "W"): 9,
                            ("E", "E"): 0,
                        },
                        "Truck": {
                            ("N", "N"): 0,
                            ("N", "S"): 5,
                            ("N", "W"): 0,
                            ("N", "E"): 4,
                            ("S", "N"): 1,
                            ("S", "S"): 0,
                            ("S", "W"): 0,
                            ("S", "E"): 0,
                            ("W", "N"): 1,
                            ("W", "S"): 1,
                            ("W", "W"): 0,
                            ("W", "E"): 7,
                            ("E", "N"): 6,
                            ("E", "S"): 0,
                            ("E", "W"): 3,
                            ("E", "E"): 0,
                        },
                        "Truck with trailer": {
                            ("N", "N"): 0,
                            ("N", "S"): 6,
                            ("N", "W"): 0,
                            ("N", "E"): 6,
                            ("S", "N"): 5,
                            ("S", "S"): 0,
                            ("S", "W"): 0,
                            ("S", "E"): 0,
                            ("W", "N"): 0,
                            ("W", "S"): 1,
                            ("W", "W"): 0,
                            ("W", "E"): 1,
                            ("E", "N"): 2,
                            ("E", "S"): 0,
                            ("E", "W"): 0,
                            ("E", "E"): 0,
                        },
                        "Semi trailer truck": {
                            ("N", "N"): 0,
                            ("N", "S"): 0,
                            ("N", "W"): 0,
                            ("N", "E"): 0,
                            ("S", "N"): 0,
                            ("S", "S"): 0,
                            ("S", "W"): 0,
                            ("S", "E"): 0,
                            ("W", "N"): 0,
                            ("W", "S"): 0,
                            ("W", "W"): 0,
                            ("W", "E"): 0,
                            ("E", "N"): 0,
                            ("E", "S"): 0,
                            ("E", "W"): 0,
                            ("E", "E"): 0,
                        },
                        "Bus": {
                            ("N", "N"): 0,
                            ("N", "S"): 4,
                            ("N", "W"): 0,
                            ("N", "E"): 0,
                            ("S", "N"): 3,
                            ("S", "S"): 0,
                            ("S", "W"): 0,
                            ("S", "E"): 0,
                            ("W", "N"): 0,
                            ("W", "S"): 0,
                            ("W", "W"): 0,
                            ("W", "E"): 0,
                            ("E", "N"): 0,
                            ("E", "S"): 2,
                            ("E", "W"): 0,
                            ("E", "E"): 0,
                        },
                    },
                    vehicle_classes_percentage={
                        "Car": {
                            ("N", "N"): None,
                            ("N", "S"): 0.8679245283018868,
                            ("N", "W"): 0.75,
                            ("N", "E"): 0.8445945945945946,
                            ("S", "N"): 0.8778625954198473,
                            ("S", "S"): None,
                            ("S", "W"): 0.9245283018867925,
                            ("S", "E"): None,
                            ("W", "N"): 0.9,
                            ("W", "S"): 0.8983050847457628,
                            ("W", "W"): None,
                            ("W", "E"): 0.8505747126436781,
                            ("E", "N"): 0.8814814814814815,
                            ("E", "S"): 0.8387096774193549,
                            ("E", "W"): 0.8456375838926175,
                            ("E", "E"): None,
                        },
                        "Motorbike": {
                            ("N", "N"): None,
                            ("N", "S"): 0.0,
                            ("N", "W"): 0.0,
                            ("N", "E"): 0.006756756756756757,
                            ("S", "N"): 0.0,
                            ("S", "S"): None,
                            ("S", "W"): 0.0,
                            ("S", "E"): None,
                            ("W", "N"): 0.02,
                            ("W", "S"): 0.03389830508474576,
                            ("W", "W"): None,
                            ("W", "E"): 0.034482758620689655,
                            ("E", "N"): 0.0,
                            ("E", "S"): 0.03225806451612903,
                            ("E", "W"): 0.03355704697986577,
                            ("E", "E"): None,
                        },
                        "Car with trailer": {
                            ("N", "N"): None,
                            ("N", "S"): 0.0,
                            ("N", "W"): 0.0,
                            ("N", "E"): 0.006756756756756757,
                            ("S", "N"): 0.003816793893129771,
                            ("S", "S"): None,
                            ("S", "W"): 0.018867924528301886,
                            ("S", "E"): None,
                            ("W", "N"): 0.0,
                            ("W", "S"): 0.0,
                            ("W", "W"): None,
                            ("W", "E"): 0.005747126436781609,
                            ("E", "N"): 0.014814814814814815,
                            ("E", "S"): 0.0,
                            ("E", "W"): 0.013422818791946308,
                            ("E", "E"): None,
                        },
                        "Transporter with window": {
                            ("N", "N"): None,
                            ("N", "S"): 0.033962264150943396,
                            ("N", "W"): 0.0,
                            ("N", "E"): 0.02027027027027027,
                            ("S", "N"): 0.05725190839694656,
                            ("S", "S"): None,
                            ("S", "W"): 0.018867924528301886,
                            ("S", "E"): None,
                            ("W", "N"): 0.02,
                            ("W", "S"): 0.01694915254237288,
                            ("W", "W"): None,
                            ("W", "E"): 0.017241379310344827,
                            ("E", "N"): 0.02962962962962963,
                            ("E", "S"): 0.0,
                            ("E", "W"): 0.026845637583892617,
                            ("E", "E"): None,
                        },
                        "Truck": {
                            ("N", "N"): None,
                            ("N", "S"): 0.018867924528301886,
                            ("N", "W"): 0.0,
                            ("N", "E"): 0.02702702702702703,
                            ("S", "N"): 0.003816793893129771,
                            ("S", "S"): None,
                            ("S", "W"): 0.0,
                            ("S", "E"): None,
                            ("W", "N"): 0.02,
                            ("W", "S"): 0.01694915254237288,
                            ("W", "W"): None,
                            ("W", "E"): 0.040229885057471264,
                            ("E", "N"): 0.044444444444444446,
                            ("E", "S"): 0.0,
                            ("E", "W"): 0.020134228187919462,
                            ("E", "E"): None,
                        },
                        "Transporter without window": {
                            ("N", "N"): None,
                            ("N", "S"): 0.04150943396226415,
                            ("N", "W"): 0.25,
                            ("N", "E"): 0.05405405405405406,
                            ("S", "N"): 0.026717557251908396,
                            ("S", "S"): None,
                            ("S", "W"): 0.03773584905660377,
                            ("S", "E"): None,
                            ("W", "N"): 0.04,
                            ("W", "S"): 0.01694915254237288,
                            ("W", "W"): None,
                            ("W", "E"): 0.04597701149425287,
                            ("E", "N"): 0.014814814814814815,
                            ("E", "S"): 0.06451612903225806,
                            ("E", "W"): 0.06040268456375839,
                            ("E", "E"): None,
                        },
                        "Truck with trailer": {
                            ("N", "N"): None,
                            ("N", "S"): 0.022641509433962263,
                            ("N", "W"): 0.0,
                            ("N", "E"): 0.04054054054054054,
                            ("S", "N"): 0.019083969465648856,
                            ("S", "S"): None,
                            ("S", "W"): 0.0,
                            ("S", "E"): None,
                            ("W", "N"): 0.0,
                            ("W", "S"): 0.01694915254237288,
                            ("W", "W"): None,
                            ("W", "E"): 0.005747126436781609,
                            ("E", "N"): 0.014814814814814815,
                            ("E", "S"): 0.0,
                            ("E", "W"): 0.0,
                            ("E", "E"): None,
                        },
                        "Semi trailer truck": {
                            ("N", "N"): None,
                            ("N", "S"): 0.0,
                            ("N", "W"): 0.0,
                            ("N", "E"): 0.0,
                            ("S", "N"): 0.0,
                            ("S", "S"): None,
                            ("S", "W"): 0.0,
                            ("S", "E"): None,
                            ("W", "N"): 0.0,
                            ("W", "S"): 0.0,
                            ("W", "W"): None,
                            ("W", "E"): 0.0,
                            ("E", "N"): 0.0,
                            ("E", "S"): 0.0,
                            ("E", "W"): 0.0,
                            ("E", "E"): None,
                        },
                        "Bus": {
                            ("N", "N"): None,
                            ("N", "S"): 0.01509433962264151,
                            ("N", "W"): 0.0,
                            ("N", "E"): 0.0,
                            ("S", "N"): 0.011450381679389313,
                            ("S", "S"): None,
                            ("S", "W"): 0.0,
                            ("S", "E"): None,
                            ("W", "N"): 0.0,
                            ("W", "S"): 0.0,
                            ("W", "W"): None,
                            ("W", "E"): 0.0,
                            ("E", "N"): 0.0,
                            ("E", "S"): 0.06451612903225806,
                            ("E", "W"): 0.0,
                            ("E", "E"): None,
                        },
                    },
                    turn_movements_percentage={
                        ("N", "N"): 0.0,
                        ("N", "S"): 0.6354916067146283,
                        ("N", "W"): 0.009592326139088728,
                        ("N", "E"): 0.354916067146283,
                        ("S", "N"): 0.8317460317460318,
                        ("S", "S"): 0.0,
                        ("S", "W"): 0.16825396825396827,
                        ("S", "E"): 0.0,
                        ("W", "N"): 0.17667844522968199,
                        ("W", "S"): 0.20848056537102475,
                        ("W", "W"): 0.0,
                        ("W", "E"): 0.6148409893992933,
                        ("E", "N"): 0.42857142857142855,
                        ("E", "S"): 0.09841269841269841,
                        ("E", "W"): 0.473015873015873,
                        ("E", "E"): 0.0,
                    },
                    total_percentage={
                        ("N", "N"): 0.0,
                        ("N", "S"): 0.19924812030075187,
                        ("N", "W"): 0.0030075187969924814,
                        ("N", "E"): 0.11127819548872181,
                        ("S", "N"): 0.19699248120300752,
                        ("S", "S"): 0.0,
                        ("S", "W"): 0.03984962406015038,
                        ("S", "E"): 0.0,
                        ("W", "N"): 0.03759398496240601,
                        ("W", "S"): 0.0443609022556391,
                        ("W", "W"): 0.0,
                        ("W", "E"): 0.13082706766917293,
                        ("E", "N"): 0.10150375939849623,
                        ("E", "S"): 0.02330827067669173,
                        ("E", "W"): 0.11203007518796992,
                        ("E", "E"): 0.0,
                    },
                    phf={
                        ("N", "N"): None,
                        ("N", "S"): 0.7443820224719101,
                        ("N", "W"): 0.25,
                        ("N", "E"): 0.7254901960784313,
                        ("S", "N"): 0.808641975308642,
                        ("S", "S"): None,
                        ("S", "W"): 0.6973684210526315,
                        ("S", "E"): None,
                        ("W", "N"): 0.8928571428571429,
                        ("W", "S"): 0.8194444444444444,
                        ("W", "W"): None,
                        ("W", "E"): 0.7131147540983607,
                        ("E", "N"): 0.8035714285714286,
                        ("E", "S"): 0.5961538461538461,
                        ("E", "W"): 0.8465909090909091,
                        ("E", "E"): None,
                    },
                ),
            ],
        )

        sheet: OdmTimeSeriesWorksheet
        for sheet in sheets:
            for direction_name_key in sheet.direction_names:
                self.assertIsInstance(direction_name_key, XlsCardinalPoint)

    def test_odm_time_series_sheets_creation_with_no_data(self):
        """test the creation of the ODM time series sheets without data"""
        measurement = ArgosMeasurementFactory()
        configuration = ReportConfiguration(
            timezone=pytz.timezone("UTC"),
            period=(
                datetime.datetime(2019, 7, 10, 10, tzinfo=pytz.utc),
                datetime.datetime(2019, 7, 10, 10, 59, 59, tzinfo=pytz.utc),
            ),
            vehicle_classes=(
                VehicleClasses.CAR,
                VehicleClasses.BICYCLE,
            ),
        )
        direction_names = {
            XlsCardinalPoint.NORTH: "Milkyway",
            XlsCardinalPoint.SOUTH: "Andromeda I",
        }

        creator = OdmTimeSeriesWorksheetCreator(
            measurement.analyze(),
            direction_names=direction_names,
            configuration=configuration,
        )

        sheets = creator.get_report_sheets()

        exp_data = [
            (
                datetime.datetime(2019, 7, 10, 10, tzinfo=pytz.UTC),
                {("N", "N"): 0, ("N", "S"): 0, ("S", "N"): 0, ("S", "S"): 0},
            ),
            (
                datetime.datetime(2019, 7, 10, 10, 10, tzinfo=pytz.UTC),
                {("N", "N"): 0, ("N", "S"): 0, ("S", "N"): 0, ("S", "S"): 0},
            ),
            (
                datetime.datetime(2019, 7, 10, 10, 20, tzinfo=pytz.UTC),
                {("N", "N"): 0, ("N", "S"): 0, ("S", "N"): 0, ("S", "S"): 0},
            ),
            (
                datetime.datetime(2019, 7, 10, 10, 30, tzinfo=pytz.UTC),
                {("N", "N"): 0, ("N", "S"): 0, ("S", "N"): 0, ("S", "S"): 0},
            ),
            (
                datetime.datetime(2019, 7, 10, 10, 40, tzinfo=pytz.UTC),
                {("N", "N"): 0, ("N", "S"): 0, ("S", "N"): 0, ("S", "S"): 0},
            ),
            (
                datetime.datetime(2019, 7, 10, 10, 50, tzinfo=pytz.UTC),
                {("N", "N"): 0, ("N", "S"): 0, ("S", "N"): 0, ("S", "S"): 0},
            ),
        ]

        exp_data_peak_hour = [
            (
                datetime.datetime(2019, 7, 10, 10, tzinfo=pytz.UTC),
                {("N", "N"): 0, ("N", "S"): 0, ("S", "N"): 0, ("S", "S"): 0},
            ),
            (
                datetime.datetime(2019, 7, 10, 10, 15, tzinfo=pytz.UTC),
                {("N", "N"): 0, ("N", "S"): 0, ("S", "N"): 0, ("S", "S"): 0},
            ),
            (
                datetime.datetime(2019, 7, 10, 10, 30, tzinfo=pytz.UTC),
                {("N", "N"): 0, ("N", "S"): 0, ("S", "N"): 0, ("S", "S"): 0},
            ),
            (
                datetime.datetime(2019, 7, 10, 10, 45, tzinfo=pytz.UTC),
                {("N", "N"): 0, ("N", "S"): 0, ("S", "N"): 0, ("S", "S"): 0},
            ),
        ]

        exp_summary = {
            "grand_total": {("N", "N"): 0, ("N", "S"): 0, ("S", "N"): 0, ("S", "S"): 0},
            "vehicle_classes_total": {
                "Car": {("N", "N"): 0, ("N", "S"): 0, ("S", "N"): 0, ("S", "S"): 0},
            },
            "vehicle_classes_percentage": {
                "Car": {
                    ("N", "N"): None,
                    ("N", "S"): None,
                    ("S", "N"): None,
                    ("S", "S"): None,
                },
            },
            "turn_movements_percentage": {
                ("N", "N"): None,
                ("N", "S"): None,
                ("S", "N"): None,
                ("S", "S"): None,
            },
            "total_percentage": {
                ("N", "N"): None,
                ("N", "S"): None,
                ("S", "N"): None,
                ("S", "S"): None,
            },
        }

        exp_summary_peak_hour = dict(
            exp_summary,
            phf={
                ("N", "N"): None,
                ("N", "S"): None,
                ("S", "N"): None,
                ("S", "S"): None,
            },
        )

        exp_sheets = [
            OdmTimeSeriesWorksheet("Car", direction_names, exp_data),
            OdmTimeSeriesWorksheet("Bicycle", direction_names, exp_data),
            OdmTimeSeriesWorksheet(
                "Total volume vehicle bins", direction_names, exp_data, **exp_summary
            ),
            OdmTimeSeriesWorksheet(
                "Peak hour morning",
                direction_names,
                exp_data_peak_hour,
                **exp_summary_peak_hour,
            ),
        ]

        self.assertEqual(sheets, exp_sheets)

    def test_odm_time_series_sheets_creation_with_no_period_and_directions(self):
        """test the creation of the ODM time series sheets without no period and
        directions provided"""
        measurement = ArgosMeasurementFactory()
        creator = OdmTimeSeriesWorksheetCreator(
            measurement.analyze(), direction_names={}
        )
        sheets = creator.get_report_sheets()
        self.assertFalse(sheets)


class MeasurementXlsMainStreetReporterTests(TestCase):
    """test cases for the "main street" measurement XLS reporting"""

    maxDiff = None

    def setUp(self):
        call_command("load_data", "measurement.json", verbosity=0)
        # self.refresh_continuous_aggregate()
        self.measurement = ArgosMeasurement.objects.get(id=2)
        self.vehicle_classes = list(VehicleClasses)
        self.configuration = ReportConfiguration(
            timezone=pytz.timezone("Europe/Vienna"),
            period=(
                datetime.datetime(2018, 9, 27, 14, 10, tzinfo=pytz.utc),
                datetime.datetime(2018, 9, 27, 14, 12, 1, tzinfo=pytz.utc),
            ),
            vehicle_classes=self.vehicle_classes,
        )

    def test_raw_data_sheets_creation(self):
        """test the creation of the raw speed data sheet from query set"""
        creator = RawDataSpeedWorksheetCreator(
            self.measurement.analyze(),
            direction_names={},
            configuration=self.configuration,
        )
        exp_data = [
            (
                datetime.datetime(2018, 9, 27, 14, 10, tzinfo=pytz.utc),
                "N",
                "S",
                "CAR",
                55.32,
            ),
            (
                datetime.datetime(2018, 9, 27, 14, 10, tzinfo=pytz.utc),
                "N",
                "S",
                "BICYCLE",
                20.0,
            ),
            (
                datetime.datetime(2018, 9, 27, 14, 10, tzinfo=pytz.utc),
                "N",
                "S",
                "CAR_W_TRAILER",
                26.0,
            ),
            (
                datetime.datetime(2018, 9, 27, 14, 10, tzinfo=pytz.utc),
                "S",
                "N",
                "CAR",
                36.94,
            ),
            (
                datetime.datetime(2018, 9, 27, 14, 10, tzinfo=pytz.utc),
                "S",
                "N",
                "TRANSPORTER_WO_WINDOW",
                35.0,
            ),
        ]

        sheets = creator.get_report_sheets()
        # The .xsls file should contain only one raw speed data sheet included
        self.assertEqual(1, len(sheets))
        sheets_data_rows = [
            (
                row["sampled_time"],
                row["origin"],
                row["destination"],
                row["vehicle_class"],
                row["speed"],
            )
            for row in sheets[0].data
        ]
        self.assertEqual(sheets_data_rows, exp_data)
