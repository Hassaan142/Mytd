# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import datetime
import io
import json
import os
import tempfile
from io import BytesIO
from unittest import mock

import numpy as np
import pandas as pd
import pytz
from django.contrib.gis.geos import Point
from django.core.files import File
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image

from accounts.tests.factory import CustomerUserFactory
from measuring.configuration.argosconfigfile import ArgosConfigFileEncrypt
from measuring.data.managers import DayTimes
from measuring.data.models import AggDataForTerminatedUploads
from measuring.exceptions import (
    ArgosMeasurementTrackCountingFailed,
    ArgosMeasurementUploadBrokenCountingFileException,
    ArgosMeasurementUploadBrokenMotFileException,
)
from measuring.importing.argos import (
    ArgosDistance,
    ArgosMeasurementFileParser,
    ArgosPolygon,
    ArgosPortLine,
    ArgosTrackCountingConfig,
    ArgosVehicleClasses,
)
from measuring.importing.tests.port_lines import (
    DISTANCES_EKZ_WEIDEN,
    PORT_LINES_EKZ_WEIDEN,
    PORT_LINES_MAUSPFAD,
    SAMPLE_POLYGONS,
)
from measuring.models import (
    ArgosMeasurement,
    ArgosMeasurementDataSet,
    ArgosMeasurementUpload,
    Measurement,
    MeasurementDataSet,
    MeasuringInstrument,
    MeasuringSite,
    create_measuring_site_if_not_exists,
)
from measuring.tests.factory import (
    ArgosInstrumentConfigurationFactory,
    ArgosInstrumentStatusFactory,
    ArgosMeasurementFactory,
    MeasuringInstrumentFactory,
    MeasuringSiteFactory,
)
from measuring.utils.argos.datastructures import ArgosODFilter
from measuring.utils.datastructures import (
    MeasuringObjectMultiDirection,
    MeasuringObjectVehicleClass,
    VehicleGroup,
)
from organizations.tests.factory import CustomerFactory
from utils.encryption import generate_rsa_private_key, generate_rsa_private_key_encoded


class MeasuringInstrumentModelTests(TestCase):
    def test_wifi_ssid_contains_serial(self):
        ArgosInstrumentStatusFactory(
            measuring_instrument__serial="AG0000001",
        )

        measuring_instrument = MeasuringInstrument.objects.get(
            serial="AG0000001", instrument_type="argos"
        )

        self.assertEqual(measuring_instrument.status.wifi_ssid, "argos-AG0000001")

    def test_argos_encrypted_configuration_file(self):
        private_key = generate_rsa_private_key()
        config = ArgosInstrumentConfigurationFactory(
            measuring_instrument__instrument_type="argos",
            measuring_instrument__set_up_provision=True,
            measuring_instrument__set_up_provision__device_public_key__from_private_key=private_key,
            measuring_instrument__serial="AG0000001",
            gui_username="admin",
            gui_password="qwerty",
            gui_customer_name="Traffic GmbH",
            gui_customer_description="Intelligent traffic solutions",
            gui_admin_password="test",
            debug_mode=True,
            record_video=False,
            video_quality=None,
            distance_measurement=True,
            battery_type=3,
            battery_ta_hours=24,
            battery_standby_hours=72,
            battery_count=1,
        )

        encrypted_config = config.file.read()
        decrypted_config = ArgosConfigFileEncrypt.decrypt_content(
            encrypted_config,
            device_private_key=generate_rsa_private_key_encoded(private_key),
            server_public_key=config.measuring_instrument.server_public_key,
        )
        config_data = json.loads(decrypted_config)

        self.assertEqual(
            config_data,
            {
                "username": "admin",
                "password": "qwerty",
                "customer_name": "Traffic GmbH",
                "customer_information": "Intelligent traffic solutions",
                "debug_mode": True,
                "record_video": False,
                "distance_measurement": True,
                "battery_type": 3,
                "battery_ta_hours": 24,
                "battery_standby_hours": 72,
                "battery_count": 1,
                "video_quality": None,
                "serial": "AG0000001",
                "superAdminPassword": "test",
                "superAdminUsername": "admin",
            },
        )

    def test_should_update_quota(self):
        one_hour_ago = timezone.now() - datetime.timedelta(hours=1)
        one_hour_later = timezone.now() + datetime.timedelta(hours=1)

        mi_with_no_flat_rate = MeasuringInstrumentFactory()
        mi_with_earlier_flat_rate_start_date = MeasuringInstrumentFactory(
            flat_rate_start_date=one_hour_ago
        )
        mi_with_later_flat_rate_end_date = MeasuringInstrumentFactory(
            flat_rate_end_date=one_hour_later
        )
        mi_with_complete_flat_rate = MeasuringInstrumentFactory(
            flat_rate_start_date=one_hour_ago, flat_rate_end_date=one_hour_later
        )

        self.assertEqual(mi_with_no_flat_rate.not_inside_flatrate_timeframe, True)

        self.assertEqual(
            mi_with_earlier_flat_rate_start_date.not_inside_flatrate_timeframe, False
        )
        with mock.patch.object(
            timezone, "now", return_value=one_hour_ago - datetime.timedelta(hours=1)
        ):
            self.assertEqual(
                mi_with_earlier_flat_rate_start_date.not_inside_flatrate_timeframe, True
            )

        self.assertEqual(
            mi_with_later_flat_rate_end_date.not_inside_flatrate_timeframe, False
        )
        with mock.patch.object(
            timezone, "now", return_value=one_hour_later + datetime.timedelta(hours=1)
        ):
            self.assertEqual(
                mi_with_later_flat_rate_end_date.not_inside_flatrate_timeframe, True
            )
        self.assertEqual(
            mi_with_complete_flat_rate.not_inside_flatrate_timeframe, False
        )
        with mock.patch.object(
            timezone, "now", return_value=one_hour_later + datetime.timedelta(hours=1)
        ):
            self.assertEqual(
                mi_with_complete_flat_rate.not_inside_flatrate_timeframe, True
            )

        with mock.patch.object(
            timezone, "now", return_value=one_hour_ago - datetime.timedelta(hours=1)
        ):
            self.assertEqual(
                mi_with_complete_flat_rate.not_inside_flatrate_timeframe, True
            )

    @mock.patch.object(
        timezone, "now", return_value=datetime.datetime(2023, 9, 22, tzinfo=pytz.UTC)
    )
    def test_is_flat_rate_active(self, timezone_now_mock):
        measuring_instrument = MeasuringInstrumentFactory(
            serial="AG0000001",
            flat_rate_start_date=datetime.datetime(2023, 9, 1, tzinfo=pytz.UTC),
            flat_rate_end_date=datetime.datetime(2023, 9, 30, tzinfo=pytz.UTC),
        )
        self.assertTrue(measuring_instrument.is_flat_rate_active)

        measuring_instrument.flat_rate_start_date = None
        measuring_instrument.save()
        self.assertTrue(measuring_instrument.is_flat_rate_active)

        measuring_instrument.flat_rate_start_date = datetime.datetime(
            2023, 9, 1, tzinfo=pytz.UTC
        )
        measuring_instrument.flat_rate_end_date = None
        measuring_instrument.save()
        self.assertFalse(measuring_instrument.is_flat_rate_active)

        measuring_instrument.flat_rate_start_date = None
        measuring_instrument.flat_rate_end_date = None
        measuring_instrument.save()
        self.assertFalse(measuring_instrument.is_flat_rate_active)

        measuring_instrument.flat_rate_start_date = timezone_now_mock.return_value
        measuring_instrument.flat_rate_end_date = timezone_now_mock.return_value
        measuring_instrument.save()
        self.assertTrue(measuring_instrument.is_flat_rate_active)


class MeasuringSiteModelTests(TestCase):
    def test_get_or_create_in_radius(self):
        measuring_site = MeasuringSiteFactory(coordinates=Point(6.67964, 50.89197))

        # test site with same coordinates
        site, created = MeasuringSite.objects.get_or_create_in_radius(
            Point(6.67964, 50.89197),
            10,
            creator=measuring_site.creator,
            defaults={"name": "Visteonstrasse"},
        )
        self.assertFalse(created)
        self.assertEqual(site.id, measuring_site.id)

        # test site within coordinates (9.8m distance)
        # for distance calculation use haversine formula:
        # https://stackoverflow.com/questions/15736995/how-can-i-quickly-estimate-the-distance-between-two-latitude-longitude-points
        site, created = MeasuringSite.objects.get_or_create_in_radius(
            Point(6.6795, 50.89197),
            10,
            creator=measuring_site.creator,
            defaults={
                "name": "Visteonstrasse",
            },
        )
        self.assertFalse(created)
        self.assertEqual(site.id, measuring_site.id)

        # test site outside coordinates (13.3m distance)
        # for distance calculation use haversine formula:
        # https://stackoverflow.com/questions/15736995/how-can-i-quickly-estimate-the-distance-between-two-latitude-longitude-points
        site, created = MeasuringSite.objects.get_or_create_in_radius(
            Point(6.67945, 50.89197),
            10,
            creator=measuring_site.creator,
            defaults={
                "name": "Visteonstrasse",
            },
        )
        self.assertTrue(created)
        self.assertTrue(
            MeasuringSite.objects.filter(
                name="Visteonstrasse",
                coordinates=Point(6.67945, 50.89197),
                creator=measuring_site.creator,
                owner=measuring_site.owner,
            ).exists()
        )

    @override_settings(MEDIA_ROOT=tempfile.gettempdir())
    def test_duplicate_measuring_site(self):
        """Test `duplicate measuring site and related entities"""

        customer = CustomerFactory()
        customer.save()
        new_customer = CustomerFactory()
        new_customer.save()
        measuring_site = MeasuringSiteFactory.build(
            owner=customer,
            creator=CustomerUserFactory(),
            coordinates=Point(6.67964, 50.89197),
        )
        measuring_site.save()
        duplicated_measuring_site = measuring_site.duplicate(new_customer)

        self.assertGreater(measuring_site.id, 0)
        self.assertGreater(duplicated_measuring_site.id, 0)
        self.assertNotEqual(measuring_site.id, duplicated_measuring_site.id)

        # clean up
        measuring_site.delete()
        duplicated_measuring_site.delete()
        customer.delete()
        new_customer.delete()

    @override_settings(MEDIA_ROOT=tempfile.gettempdir())
    @mock.patch(
        "measuring.models.get_static_map_with_centered_marker",
        autospec=True,
        return_value=BytesIO(b""),
    )
    def test_create_download_static_map(self, download_static_map_mock):
        """Test `download_static_map` constructor argument"""

        # test on initialization without save
        MeasuringSiteFactory.build(
            coordinates=Point(6.67964, 50.89197), download_static_map=True
        )
        self.assertEqual(download_static_map_mock.call_count, 1)
        # clean up
        download_static_map_mock.reset_mock()

        # test on save if coordinates are on initialization missing
        measuring_site = MeasuringSiteFactory.build(
            creator=CustomerUserFactory(),
            coordinates=None,
            static_map=None,
            download_static_map=True,
        )
        download_static_map_mock.assert_not_called()
        measuring_site.coordinates = Point(6.67964, 50.89197)
        measuring_site.save()
        self.assertEqual(download_static_map_mock.call_count, 1)
        # clean up
        download_static_map_mock.reset_mock()
        measuring_site.delete()

        # test on create
        measuring_site = MeasuringSiteFactory(
            coordinates=Point(6.67964, 50.89197), download_static_map=True
        )
        self.assertEqual(download_static_map_mock.call_count, 1)
        # clean up
        download_static_map_mock.reset_mock()
        measuring_site.delete()

        # test on get_or_create
        measuring_site, created = MeasuringSite.objects.get_or_create(
            creator=CustomerUserFactory(),
            coordinates=Point(6.67964, 50.89197),
            defaults={"download_static_map": True},
        )
        self.assertEqual(download_static_map_mock.call_count, 1)

    @mock.patch(
        "measuring.models.reverse_geocode",
        autospec=True,
        return_value={
            "city": "Kerpen",
            "country_code": "DE",
            "postal_code": "50170",
            "region": "Rhein-Erft-Kreis",
            "street": "Heinrich-Hertz-Straße",
        },
    )
    def test_create_download_address(self, download_address_mock):
        """Test `download_address` constructor argument"""

        # test on initialization without save
        MeasuringSiteFactory.build(
            coordinates=Point(6.67964, 50.89197), download_address=True
        )
        self.assertEqual(download_address_mock.call_count, 1)
        # clean up
        download_address_mock.reset_mock()

        # test on save if coordinates are on initialization missing
        measuring_site = MeasuringSiteFactory.build(
            creator=CustomerUserFactory(), coordinates=None, download_address=True
        )
        download_address_mock.assert_not_called()
        measuring_site.coordinates = Point(6.67964, 50.89197)
        measuring_site.save()
        self.assertEqual(download_address_mock.call_count, 1)
        # clean up
        download_address_mock.reset_mock()
        measuring_site.delete()

        # test on create
        measuring_site = MeasuringSiteFactory.create(
            coordinates=Point(6.67964, 50.89197), download_address=True
        )
        self.assertEqual(download_address_mock.call_count, 1)
        # clean up
        download_address_mock.reset_mock()
        measuring_site.delete()

        # test on get_or_create
        measuring_site, created = MeasuringSite.objects.get_or_create(
            creator=CustomerUserFactory(),
            coordinates=Point(6.67964, 50.89197),
            defaults={"download_address": True},
        )
        self.assertEqual(download_address_mock.call_count, 1)

    @override_settings(MEDIA_ROOT=tempfile.gettempdir())
    @mock.patch("measuring.models.get_static_map_with_centered_marker", autospec=True)
    def test_download_static_map(self, download_static_map_mock):
        # create static map
        static_map_img = Image.new("RGB", size=(50, 50))
        static_map_img_f = BytesIO()
        static_map_img.save(static_map_img_f, "PNG")
        static_map_img_f.seek(0)
        download_static_map_mock.return_value = static_map_img_f

        measuring_site = MeasuringSiteFactory()
        measuring_site.download_static_map()
        measuring_site.save()

        self.assertEqual(download_static_map_mock.call_count, 1)

        measuring_site = MeasuringSite.objects.get(id=measuring_site.id)
        self.assertEqual(measuring_site.static_map.read(), static_map_img_f.getvalue())

    @mock.patch(
        "measuring.models.reverse_geocode",
        autospec=True,
        return_value={
            "city": "Kerpen",
            "country_code": "DE",
            "postal_code": "50170",
            "region": "Rhein-Erft-Kreis",
            "street": "Heinrich-Hertz-Straße",
        },
    )
    def test_download_address(self, download_address_mock):
        measuring_site = MeasuringSiteFactory()
        measuring_site.download_address()
        measuring_site.save()

        self.assertEqual(download_address_mock.call_count, 1)

        self.assertTrue(
            MeasuringSite.objects.filter(
                address_street="Heinrich-Hertz-Straße",
                address_city="Kerpen",
                address_postal_code="50170",
                address_country_code="DE",
                address_region="Rhein-Erft-Kreis",
            ).exists()
        )


class MeasurementModelTests(TestCase):
    def setUp(self) -> None:
        self._records = (
            {
                "timestamp": datetime.datetime(
                    2021, 4, 26, 13, 12, 34, 12123, tzinfo=pytz.utc
                ),
                "origin_id": 1,
                "destination_id": 2,
                "vehicle_class": MeasuringObjectVehicleClass.CAR,
                "object_id": 1,
            },
            {
                "timestamp": datetime.datetime(
                    2021, 4, 26, 13, 13, 1, 98653, tzinfo=pytz.utc
                ),
                "origin_id": 2,
                "destination_id": 1,
                "vehicle_class": MeasuringObjectVehicleClass.TRUCK,
                "object_id": 2,
            },
            {
                "timestamp": datetime.datetime(
                    2021, 4, 26, 13, 15, 27, 345543, tzinfo=pytz.utc
                ),
                "origin_id": 3,
                "destination_id": 2,
                "vehicle_class": MeasuringObjectVehicleClass.CAR_W_TRAILER,
                "object_id": 3,
            },
        )
        self.measurement = ArgosMeasurementFactory(
            direction_names={
                "E": "Rösrather Str. E",
                "N": "Rather Mauspfad",
                "W": "Rösrather Str. W",
            },
            data_set__directions=[
                MeasuringObjectMultiDirection.E,
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.W,
            ],
            data_set__measurement_records=self._records,
            data_set__data_start=datetime.datetime(2021, 4, 25, tzinfo=pytz.utc),
            data_set__data_end=datetime.datetime(2021, 4, 27, tzinfo=pytz.utc),
        )

    def test_create(self):
        """
        Test successful `create`
        """
        creator = CustomerUserFactory()
        measuring_site = MeasuringSiteFactory(creator=creator)
        create_kwargs = dict(
            measuring_site=measuring_site,
            creator=creator,
            owner=creator.organization,
            coordinates=measuring_site.coordinates,
        )

        Measurement.objects.create(**create_kwargs)
        self.assertTrue(Measurement.objects.filter(**create_kwargs).exists())

    def test_export_csv(self):
        measurement: ArgosMeasurement = self.measurement
        buff = io.BytesIO()
        measurement.to_unix_csv(buff)
        data_str = (
            '"sampled_time","origin","destination","class"\n"2021-04-26'
            ' 13:10:00.000000+00:00","Rösrather Str. E","Rather'
            ' Mauspfad","CAR"\n"2021-04-26 13:10:00.000000+00:00","Rather'
            ' Mauspfad","Rösrather Str. E","TRUCK"\n"2021-04-26'
            ' 13:15:00.000000+00:00","Rösrather Str. W","Rather'
            ' Mauspfad","CAR_W_TRAILER"\n'
        )
        data_bytes = data_str.encode("utf-8")
        self.assertEqual(data_bytes, buff.getvalue())

    def test_export_csv_with_intermediate_stations(self):
        measurement: ArgosMeasurement = self.measurement
        buff = io.BytesIO()
        measurement.to_unix_csv(buff, include_intermediate_stations=True)
        data_str = (
            '"sampled_time","origin","destination","class","intermediate_stations"\n'
            '"2021-04-26 13:10:00.000000+00:00","Rösrather Str. E","Rather'
            ' Mauspfad","CAR",""\n"2021-04-26 13:10:00.000000+00:00","Rather'
            ' Mauspfad","Rösrather Str. E","TRUCK",""\n"2021-04-26'
            ' 13:15:00.000000+00:00","Rösrather Str. W","Rather'
            ' Mauspfad","CAR_W_TRAILER",""\n'
        )
        data_bytes = data_str.encode("utf-8")
        self.assertEqual(data_bytes, buff.getvalue())

    def test_export_merged_measurement_csv(self):
        measurement = ArgosMeasurementFactory(
            is_merge=True,
            direction_names={
                "E": "Rösrather Str. E",
                "N": "Rather Mauspfad",
                "W": "Rösrather Str. W",
            },
        )
        ds_1 = measurement.create_data_set(
            measuring_instrument=MeasuringInstrumentFactory(serial="AG0001"),
            directions=[
                MeasuringObjectMultiDirection.E,
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.W,
            ],
        )
        ds_2 = measurement.create_data_set(
            measuring_instrument=MeasuringInstrumentFactory(serial="AG0002"),
            directions=[
                MeasuringObjectMultiDirection.E,
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.W,
            ],
        )
        ds_1.update_data_from_measurement_records(
            [
                {
                    "timestamp": datetime.datetime(
                        2021, 4, 26, 13, 12, 34, 12123, tzinfo=pytz.utc
                    ),
                    "origin_id": 1,
                    "destination_id": 2,
                    "vehicle_class": MeasuringObjectVehicleClass.CAR,
                    "object_id": 1,
                },
                {
                    "timestamp": datetime.datetime(
                        2021, 4, 26, 13, 13, 1, 98653, tzinfo=pytz.utc
                    ),
                    "origin_id": 2,
                    "destination_id": 1,
                    "vehicle_class": MeasuringObjectVehicleClass.TRUCK,
                    "object_id": 2,
                },
            ]
        )
        ds_2.update_data_from_measurement_records(
            [
                {
                    "timestamp": datetime.datetime(
                        2021, 4, 26, 13, 15, 27, 345543, tzinfo=pytz.utc
                    ),
                    "origin_id": 3,
                    "destination_id": 2,
                    "vehicle_class": MeasuringObjectVehicleClass.CAR_W_TRAILER,
                    "object_id": 1,
                },
            ]
        )

        buff = io.BytesIO()
        measurement.to_unix_csv(buff)
        data_str = (
            '"sampled_time","origin","destination","class"\n"2021-04-26'
            ' 13:10:00.000000+00:00","Rösrather Str. E","Rather'
            ' Mauspfad","CAR"\n"2021-04-26 13:10:00.000000+00:00","Rather'
            ' Mauspfad","Rösrather Str. E","TRUCK"\n"2021-04-26'
            ' 13:15:00.000000+00:00","Rösrather Str. W","Rather'
            ' Mauspfad","CAR_W_TRAILER"\n'
        )
        data_bytes = data_str.encode("utf-8")
        self.assertEqual(data_bytes, buff.getvalue())

    def test_duplicate(self):
        customer = CustomerFactory()
        customer.save()
        new_customer = CustomerFactory()
        new_customer.save()

        argos_measurement = ArgosMeasurementFactory(
            owner=customer,
            direction_names={
                "E": "Rösrather Str. E",
                "N": "Rather Mauspfad",
                "W": "Rösrather Str. W",
            },
            data_set__directions=[
                MeasuringObjectMultiDirection.E,
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.W,
            ],
            data_set__measurement_records=self._records,
            data_set__data_start=self._records[0]["timestamp"],
            data_set__data_end=self._records[-1]["timestamp"],
        )
        measurement = argos_measurement.base_ptr
        new_measurement = measurement.duplicate(owner=new_customer)

        self.assertGreater(measurement.id, 0)
        self.assertGreater(new_measurement.id, 0)
        self.assertNotEqual(customer.id, new_customer.id)

        self.assertNotEqual(measurement.owner.id, new_measurement.owner.id)
        self.assertNotEqual(measurement.id, new_measurement.id)
        self.assertNotEqual(
            measurement.measuring_site.id, new_measurement.measuring_site.id
        )

        data_sets = list(
            MeasurementDataSet.objects.filter(measurement=measurement.argos)
        )

        new_data_sets = list(
            MeasurementDataSet.objects.filter(measurement=new_measurement.argos)
        )

        self.assertEqual(len(data_sets), len(new_data_sets))

        original_objects_count = 0
        original_tracks_count = 0
        duplicated_objects_count = 0
        duplicated_tracks_count = 0
        for data_set in data_sets:
            original_objects_count += data_set.data_count
            original_tracks_count += data_set.argos.analysis_tracks.count()

        for data_set in new_data_sets:
            duplicated_objects_count += data_set.data_count
            duplicated_tracks_count += data_set.argos.analysis_tracks.count()

        self.assertGreater(duplicated_objects_count, 0)
        self.assertEqual(original_objects_count, duplicated_objects_count)
        self.assertGreater(duplicated_tracks_count, 0)
        self.assertEqual(original_tracks_count, duplicated_tracks_count)

    @timezone.override("Europe/Berlin")
    def test_export_excel_csv(self):
        measurement = self.measurement
        buff = io.BytesIO()
        measurement.to_excel_csv(buff)
        self.assertEqual(
            b"Date\tTime\tOrigin\tDestination\tClass\r\n2021-04-26\t15:12:34\tR\xc3\xb6srather"
            b" Str. E\tRather Mauspfad\tCAR\r\n2021-04-26\t15:13:01\tRather"
            b" Mauspfad\tR\xc3\xb6srather Str."
            b" E\tTRUCK\r\n2021-04-26\t15:15:27\tR\xc3\xb6srather Str. W\tRather"
            b" Mauspfad\tCAR_W_TRAILER\r\n",
            b"Date\tTime\tOrigin\tDestination\tClass\r\n2021-04-26\t15:12:34\tR\xc3\xb6srather"
            b" Str. E\tRather Mauspfad\tCAR\r\n2021-04-26\t15:13:01\tRather"
            b" Mauspfad\tR\xc3\xb6srather Str."
            b" E\tTRUCK\r\n2021-04-26\t15:15:27\tR\xc3\xb6srather Str. W\tRather"
            b" Mauspfad\tCAR_W_TRAILER\r\n",
            buff.getvalue(),
        )


class MeasurementAnalysisModelTests(TestCase):
    def setUp(self):
        self.data = [
            {
                "timestamp": datetime.datetime(
                    2018, 7, 3, 13, 32, 32, 428606, tzinfo=pytz.UTC
                ),
                "vehicle_class": MeasuringObjectVehicleClass.CAR,
                "origin": MeasuringObjectMultiDirection.E,
                "destination": MeasuringObjectMultiDirection.W,
                "speed": 55,
                "object_id": 1,
            },
            {
                "timestamp": datetime.datetime(
                    2018, 7, 3, 13, 41, 36, 912583, tzinfo=pytz.UTC
                ),
                "vehicle_class": MeasuringObjectVehicleClass.BUS,
                "origin": MeasuringObjectMultiDirection.S,
                "destination": MeasuringObjectMultiDirection.SE,
                "speed": 49,
                "object_id": 2,
            },
            {
                "timestamp": datetime.datetime(
                    2018, 7, 3, 13, 56, 42, 739134, tzinfo=pytz.UTC
                ),
                "vehicle_class": MeasuringObjectVehicleClass.CAR,
                "origin": MeasuringObjectMultiDirection.NE,
                "destination": MeasuringObjectMultiDirection.W,
                "speed": 57,
                "object_id": 3,
            },
            {
                "timestamp": datetime.datetime(
                    2018, 7, 3, 14, 21, 50, 845596, tzinfo=pytz.UTC
                ),
                "vehicle_class": MeasuringObjectVehicleClass.BUS,
                "origin": MeasuringObjectMultiDirection.E,
                "destination": MeasuringObjectMultiDirection.SW,
                "speed": 56,
                "object_id": 4,
            },
            {
                "timestamp": datetime.datetime(
                    2018, 7, 3, 14, 29, 51, 854224, tzinfo=pytz.UTC
                ),
                "vehicle_class": MeasuringObjectVehicleClass.MOTORBIKE,
                "origin": MeasuringObjectMultiDirection.SE,
                "destination": MeasuringObjectMultiDirection.SE,
                "speed": 56,
                "object_id": 5,
            },
            {
                "timestamp": datetime.datetime(
                    2018, 7, 3, 14, 44, 52, 22916, tzinfo=pytz.UTC
                ),
                "vehicle_class": MeasuringObjectVehicleClass.TRUCK,
                "origin": MeasuringObjectMultiDirection.NW,
                "destination": MeasuringObjectMultiDirection.NE,
                "speed": 52,
                "object_id": 6,
            },
            {
                "timestamp": datetime.datetime(
                    2018, 7, 3, 14, 54, 53, 966003, tzinfo=pytz.UTC
                ),
                "vehicle_class": MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW,
                "origin": MeasuringObjectMultiDirection.W,
                "destination": MeasuringObjectMultiDirection.W,
                "speed": 49,
                "object_id": 7,
            },
            {
                "timestamp": datetime.datetime(
                    2018, 7, 3, 15, 9, 54, 115555, tzinfo=pytz.UTC
                ),
                "vehicle_class": MeasuringObjectVehicleClass.TRUCK,
                "origin": MeasuringObjectMultiDirection.SW,
                "destination": MeasuringObjectMultiDirection.SE,
                "speed": 59,
                "object_id": 8,
            },
            {
                "timestamp": datetime.datetime(
                    2018, 7, 3, 15, 17, 54, 546985, tzinfo=pytz.UTC
                ),
                "vehicle_class": MeasuringObjectVehicleClass.CAR,
                "origin": MeasuringObjectMultiDirection.SW,
                "destination": MeasuringObjectMultiDirection.NE,
                "speed": 44,
                "object_id": 9,
            },
            {
                "timestamp": datetime.datetime(
                    2018, 7, 3, 15, 31, 57, 303164, tzinfo=pytz.UTC
                ),
                "vehicle_class": MeasuringObjectVehicleClass.CAR,
                "origin": MeasuringObjectMultiDirection.W,
                "destination": MeasuringObjectMultiDirection.S,
                "speed": 55,
                "object_id": 10,
            },
            {
                "timestamp": datetime.datetime(
                    2018, 7, 3, 15, 52, 57, 947425, tzinfo=pytz.UTC
                ),
                "vehicle_class": MeasuringObjectVehicleClass.CAR,
                "origin": MeasuringObjectMultiDirection.NE,
                "destination": MeasuringObjectMultiDirection.E,
                "speed": 49,
                "object_id": 11,
            },
            {
                "timestamp": datetime.datetime(
                    2018, 7, 3, 16, 27, 1, 750967, tzinfo=pytz.UTC
                ),
                "vehicle_class": MeasuringObjectVehicleClass.CAR,
                "origin": MeasuringObjectMultiDirection.N,
                "destination": MeasuringObjectMultiDirection.W,
                "speed": 40,
                "object_id": 12,
            },
            {
                "timestamp": datetime.datetime(
                    2018, 7, 3, 16, 42, 5, 3205, tzinfo=pytz.UTC
                ),
                "vehicle_class": MeasuringObjectVehicleClass.CAR,
                "origin": MeasuringObjectMultiDirection.S,
                "destination": MeasuringObjectMultiDirection.E,
                "speed": 47,
                "object_id": 13,
            },
            {
                "timestamp": datetime.datetime(
                    2018, 7, 3, 17, 1, 9, 892255, tzinfo=pytz.UTC
                ),
                "vehicle_class": MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW,
                "origin": MeasuringObjectMultiDirection.E,
                "destination": MeasuringObjectMultiDirection.SE,
                "speed": 43,
                "object_id": 14,
            },
            {
                "timestamp": datetime.datetime(
                    2018, 7, 3, 17, 31, 22, 622518, tzinfo=pytz.UTC
                ),
                "vehicle_class": MeasuringObjectVehicleClass.CAR,
                "origin": MeasuringObjectMultiDirection.NW,
                "destination": MeasuringObjectMultiDirection.E,
                "speed": 53,
                "object_id": 15,
            },
            {
                "timestamp": datetime.datetime(
                    2018, 7, 3, 17, 48, 23, 185877, tzinfo=pytz.UTC
                ),
                "vehicle_class": MeasuringObjectVehicleClass.CAR,
                "origin": MeasuringObjectMultiDirection.S,
                "destination": MeasuringObjectMultiDirection.SW,
                "speed": 49,
                "object_id": 16,
            },
            {
                "timestamp": datetime.datetime(
                    2018, 7, 3, 17, 59, 41, 611593, tzinfo=pytz.UTC
                ),
                "vehicle_class": MeasuringObjectVehicleClass.TRUCK,
                "origin": MeasuringObjectMultiDirection.E,
                "destination": MeasuringObjectMultiDirection.E,
                "speed": 51,
                "object_id": 17,
            },
            {
                "timestamp": datetime.datetime(
                    2018, 7, 3, 18, 33, 43, 942974, tzinfo=pytz.UTC
                ),
                "vehicle_class": MeasuringObjectVehicleClass.CAR,
                "origin": MeasuringObjectMultiDirection.E,
                "destination": MeasuringObjectMultiDirection.W,
                "speed": 55,
                "object_id": 18,
            },
            {
                "timestamp": datetime.datetime(
                    2018, 7, 3, 18, 45, 54, 625023, tzinfo=pytz.UTC
                ),
                "vehicle_class": MeasuringObjectVehicleClass.CAR,
                "origin": MeasuringObjectMultiDirection.E,
                "destination": MeasuringObjectMultiDirection.S,
                "speed": 56,
                "object_id": 19,
            },
            {
                "timestamp": datetime.datetime(
                    2018, 7, 3, 19, 6, 56, 898820, tzinfo=pytz.UTC
                ),
                "vehicle_class": MeasuringObjectVehicleClass.CAR,
                "origin": MeasuringObjectMultiDirection.N,
                "destination": MeasuringObjectMultiDirection.W,
                "speed": 39,
                "object_id": 20,
            },
        ]

        self.measurement = ArgosMeasurementFactory(
            data_set__data_start=self.data[0]["timestamp"],
            data_set__data_end=self.data[-1]["timestamp"],
            data_set__directions=list(MeasuringObjectMultiDirection),
        )

        AggDataForTerminatedUploads.objects.bulk_create_from_data(
            self.data, self.measurement.data_set.argos
        )

    def test_analysis_odm(self):
        """
        Test origin destination matrix analysis
        """
        df = self.measurement.analyze_vehicles().odm(
            pivot_by="vehicle_class", margins=True, margins_name="all"
        )
        exp_data = {
            (MeasuringObjectMultiDirection.N, MeasuringObjectMultiDirection.W): {
                MeasuringObjectVehicleClass.CAR: 2,
                MeasuringObjectVehicleClass.MOTORBIKE: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: 0,
                MeasuringObjectVehicleClass.TRUCK: 0,
                MeasuringObjectVehicleClass.BUS: 0,
                "all": 2,
            },
            (MeasuringObjectMultiDirection.W, MeasuringObjectMultiDirection.W): {
                MeasuringObjectVehicleClass.CAR: 0,
                MeasuringObjectVehicleClass.MOTORBIKE: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW: 1,
                MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: 0,
                MeasuringObjectVehicleClass.TRUCK: 0,
                MeasuringObjectVehicleClass.BUS: 0,
                "all": 1,
            },
            (MeasuringObjectMultiDirection.W, MeasuringObjectMultiDirection.S): {
                MeasuringObjectVehicleClass.CAR: 1,
                MeasuringObjectVehicleClass.MOTORBIKE: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: 0,
                MeasuringObjectVehicleClass.TRUCK: 0,
                MeasuringObjectVehicleClass.BUS: 0,
                "all": 1,
            },
            (MeasuringObjectMultiDirection.S, MeasuringObjectMultiDirection.E): {
                MeasuringObjectVehicleClass.CAR: 1,
                MeasuringObjectVehicleClass.MOTORBIKE: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: 0,
                MeasuringObjectVehicleClass.TRUCK: 0,
                MeasuringObjectVehicleClass.BUS: 0,
                "all": 1,
            },
            (MeasuringObjectMultiDirection.S, MeasuringObjectMultiDirection.SW): {
                MeasuringObjectVehicleClass.CAR: 1,
                MeasuringObjectVehicleClass.MOTORBIKE: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: 0,
                MeasuringObjectVehicleClass.TRUCK: 0,
                MeasuringObjectVehicleClass.BUS: 0,
                "all": 1,
            },
            (MeasuringObjectMultiDirection.S, MeasuringObjectMultiDirection.SE): {
                MeasuringObjectVehicleClass.CAR: 0,
                MeasuringObjectVehicleClass.MOTORBIKE: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: 0,
                MeasuringObjectVehicleClass.TRUCK: 0,
                MeasuringObjectVehicleClass.BUS: 1,
                "all": 1,
            },
            (MeasuringObjectMultiDirection.E, MeasuringObjectMultiDirection.W): {
                MeasuringObjectVehicleClass.CAR: 2,
                MeasuringObjectVehicleClass.MOTORBIKE: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: 0,
                MeasuringObjectVehicleClass.TRUCK: 0,
                MeasuringObjectVehicleClass.BUS: 0,
                "all": 2,
            },
            (MeasuringObjectMultiDirection.E, MeasuringObjectMultiDirection.S): {
                MeasuringObjectVehicleClass.CAR: 1,
                MeasuringObjectVehicleClass.MOTORBIKE: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: 0,
                MeasuringObjectVehicleClass.TRUCK: 0,
                MeasuringObjectVehicleClass.BUS: 0,
                "all": 1,
            },
            (MeasuringObjectMultiDirection.E, MeasuringObjectMultiDirection.E): {
                MeasuringObjectVehicleClass.CAR: 0,
                MeasuringObjectVehicleClass.MOTORBIKE: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: 0,
                MeasuringObjectVehicleClass.TRUCK: 1,
                MeasuringObjectVehicleClass.BUS: 0,
                "all": 1,
            },
            (MeasuringObjectMultiDirection.E, MeasuringObjectMultiDirection.SW): {
                MeasuringObjectVehicleClass.CAR: 0,
                MeasuringObjectVehicleClass.MOTORBIKE: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: 0,
                MeasuringObjectVehicleClass.TRUCK: 0,
                MeasuringObjectVehicleClass.BUS: 1,
                "all": 1,
            },
            (MeasuringObjectMultiDirection.E, MeasuringObjectMultiDirection.SE): {
                MeasuringObjectVehicleClass.CAR: 0,
                MeasuringObjectVehicleClass.MOTORBIKE: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: 1,
                MeasuringObjectVehicleClass.TRUCK: 0,
                MeasuringObjectVehicleClass.BUS: 0,
                "all": 1,
            },
            (MeasuringObjectMultiDirection.NW, MeasuringObjectMultiDirection.E): {
                MeasuringObjectVehicleClass.CAR: 1,
                MeasuringObjectVehicleClass.MOTORBIKE: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: 0,
                MeasuringObjectVehicleClass.TRUCK: 0,
                MeasuringObjectVehicleClass.BUS: 0,
                "all": 1,
            },
            (MeasuringObjectMultiDirection.NW, MeasuringObjectMultiDirection.NE): {
                MeasuringObjectVehicleClass.CAR: 0,
                MeasuringObjectVehicleClass.MOTORBIKE: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: 0,
                MeasuringObjectVehicleClass.TRUCK: 1,
                MeasuringObjectVehicleClass.BUS: 0,
                "all": 1,
            },
            (MeasuringObjectMultiDirection.SW, MeasuringObjectMultiDirection.SE): {
                MeasuringObjectVehicleClass.CAR: 0,
                MeasuringObjectVehicleClass.MOTORBIKE: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: 0,
                MeasuringObjectVehicleClass.TRUCK: 1,
                MeasuringObjectVehicleClass.BUS: 0,
                "all": 1,
            },
            (MeasuringObjectMultiDirection.SW, MeasuringObjectMultiDirection.NE): {
                MeasuringObjectVehicleClass.CAR: 1,
                MeasuringObjectVehicleClass.MOTORBIKE: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: 0,
                MeasuringObjectVehicleClass.TRUCK: 0,
                MeasuringObjectVehicleClass.BUS: 0,
                "all": 1,
            },
            (MeasuringObjectMultiDirection.SE, MeasuringObjectMultiDirection.SE): {
                MeasuringObjectVehicleClass.CAR: 0,
                MeasuringObjectVehicleClass.MOTORBIKE: 1,
                MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: 0,
                MeasuringObjectVehicleClass.TRUCK: 0,
                MeasuringObjectVehicleClass.BUS: 0,
                "all": 1,
            },
            (MeasuringObjectMultiDirection.NE, MeasuringObjectMultiDirection.W): {
                MeasuringObjectVehicleClass.CAR: 1,
                MeasuringObjectVehicleClass.MOTORBIKE: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: 0,
                MeasuringObjectVehicleClass.TRUCK: 0,
                MeasuringObjectVehicleClass.BUS: 0,
                "all": 1,
            },
            (MeasuringObjectMultiDirection.NE, MeasuringObjectMultiDirection.E): {
                MeasuringObjectVehicleClass.CAR: 1,
                MeasuringObjectVehicleClass.MOTORBIKE: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW: 0,
                MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: 0,
                MeasuringObjectVehicleClass.TRUCK: 0,
                MeasuringObjectVehicleClass.BUS: 0,
                "all": 1,
            },
            ("all", ""): {
                MeasuringObjectVehicleClass.CAR: 12,
                MeasuringObjectVehicleClass.MOTORBIKE: 1,
                MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW: 1,
                MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: 1,
                MeasuringObjectVehicleClass.TRUCK: 3,
                MeasuringObjectVehicleClass.BUS: 2,
                "all": 20,
            },
        }

        np.testing.assert_equal(exp_data, df.to_dict("index"))

    def test_analysis_odm_with_no_data(self):
        """Test that an empty DataFrame is returned if the queryset does
        not point to any data"""
        df = (
            self.measurement.analyze_vehicles()
            .filter_end_date(datetime.datetime(2000, 1, 1, tzinfo=pytz.UTC))
            .odm(pivot_by="vehicle_class", margins=True, margins_name="all")
        )
        self.assertTrue(df.empty)
        self.assertEqual(df.index.names, ["origin", "destination"])

    def test_analysis_sampled(self):
        """
        Test resampled time data grouped by vehicle class for each origin
        """
        df = self.measurement.analyze_vehicles().sampled(
            "15T", group_by="origin", freq_level=1, pivot_by="vehicle_class"
        )
        exp_df = (
            pd.DataFrame.from_dict(
                {
                    MeasuringObjectVehicleClass.CAR: {
                        (
                            MeasuringObjectMultiDirection.N,
                            pd.Timestamp("2018-07-03 16:15:00+0000", tz="UTC"),
                        ): 1,
                        (
                            MeasuringObjectMultiDirection.N,
                            pd.Timestamp("2018-07-03 19:00:00+0000", tz="UTC"),
                        ): 1,
                        (
                            MeasuringObjectMultiDirection.S,
                            pd.Timestamp("2018-07-03 16:30:00+0000", tz="UTC"),
                        ): 1,
                        (
                            MeasuringObjectMultiDirection.S,
                            pd.Timestamp("2018-07-03 17:45:00+0000", tz="UTC"),
                        ): 1,
                        (
                            MeasuringObjectMultiDirection.E,
                            pd.Timestamp("2018-07-03 13:30:00+0000", tz="UTC"),
                        ): 1,
                        (
                            MeasuringObjectMultiDirection.E,
                            pd.Timestamp("2018-07-03 18:30:00+0000", tz="UTC"),
                        ): 1,
                        (
                            MeasuringObjectMultiDirection.E,
                            pd.Timestamp("2018-07-03 18:45:00+0000", tz="UTC"),
                        ): 1,
                        (
                            MeasuringObjectMultiDirection.W,
                            pd.Timestamp("2018-07-03 15:30:00+0000", tz="UTC"),
                        ): 1,
                        (
                            MeasuringObjectMultiDirection.NE,
                            pd.Timestamp("2018-07-03 13:45:00+0000", tz="UTC"),
                        ): 1,
                        (
                            MeasuringObjectMultiDirection.NE,
                            pd.Timestamp("2018-07-03 15:45:00+0000", tz="UTC"),
                        ): 1,
                        (
                            MeasuringObjectMultiDirection.NW,
                            pd.Timestamp("2018-07-03 17:30:00+0000", tz="UTC"),
                        ): 1,
                        (
                            MeasuringObjectMultiDirection.SW,
                            pd.Timestamp("2018-07-03 15:15:00+0000", tz="UTC"),
                        ): 1,
                    },
                    MeasuringObjectVehicleClass.MOTORBIKE: {
                        (
                            MeasuringObjectMultiDirection.SE,
                            pd.Timestamp("2018-07-03 14:15:00+0000", tz="UTC"),
                        ): 1,
                    },
                    MeasuringObjectVehicleClass.TRUCK: {
                        (
                            MeasuringObjectMultiDirection.NW,
                            pd.Timestamp("2018-07-03 14:30:00+0000", tz="UTC"),
                        ): 1,
                        (
                            MeasuringObjectMultiDirection.SW,
                            pd.Timestamp("2018-07-03 15:00:00+0000", tz="UTC"),
                        ): 1,
                        (
                            MeasuringObjectMultiDirection.E,
                            pd.Timestamp("2018-07-03 17:45:00+0000", tz="UTC"),
                        ): 1,
                    },
                    MeasuringObjectVehicleClass.BUS: {
                        (
                            MeasuringObjectMultiDirection.S,
                            pd.Timestamp("2018-07-03 13:30:00+0000", tz="UTC"),
                        ): 1,
                        (
                            MeasuringObjectMultiDirection.E,
                            pd.Timestamp("2018-07-03 14:15:00+0000", tz="UTC"),
                        ): 1,
                    },
                    MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW: {
                        (
                            MeasuringObjectMultiDirection.W,
                            pd.Timestamp("2018-07-03 14:45:00+0000", tz="UTC"),
                        ): 1,
                    },
                    MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: {
                        (
                            MeasuringObjectMultiDirection.E,
                            pd.Timestamp("2018-07-03 17:00:00+0000", tz="UTC"),
                        ): 1,
                    },
                }
            )
            .fillna(0)
            .astype("int")
        )

        np.testing.assert_equal(exp_df.to_dict(), df.to_dict())

    def test_analysis_sampled_without_speed(self):
        self.measurement.data.update(speed=None)
        self.measurement.analyze_vehicles().sampled(
            "15T", group_by="origin", freq_level=1, pivot_by="vehicle_class"
        )
        # No assertions; Just check it does not throw an error;
        # The result should be the same as in `test_analysis_sampled`

    def test_analysis_sampled_with_no_data(self):
        """Test that an empty DataFrame is returned
        if the queryset does not point to any data"""
        df = (
            self.measurement.analyze_vehicles()
            .filter_end_date(datetime.datetime(2000, 1, 1, tzinfo=pytz.UTC))
            .sampled(
                "15T",
                "amount",
                "vmin",
                "vmax",
                "vavg",
                "v_percentiles",
                "v_intervals",
                group_by="vehicle_class",
            )
        )
        self.assertTrue(df.empty)

    def test_analysis_peak_hour_factor(self):
        """
        Test peak hour factor analysis
        """
        df = self.measurement.analyze_vehicles().peak_hour_factor(
            expand_with=["origin", "destination"], sub_totals=True
        )

        exp_df = pd.DataFrame.from_dict(
            {
                (
                    DayTimes.AFTERNOON,
                    "TOTAL",
                    "TOTAL",
                    pd.Timestamp("2018-07-03 13:30:00+0000", tz="UTC"),
                ): {
                    "vph_amount": 5,
                    "vp15m_amount": 2,
                    "vp15m": pd.Timestamp("2018-07-03 13:30:00+0000", tz="UTC"),
                    "PHF": 0.625,
                },
                (
                    DayTimes.AFTERNOON,
                    MeasuringObjectMultiDirection.E,
                    "TOTAL",
                    pd.Timestamp("2018-07-03 13:30:00+0000", tz="UTC"),
                ): {
                    "vph_amount": 2,
                    "vp15m_amount": 1,
                    "vp15m": pd.Timestamp("2018-07-03 13:30:00+0000", tz="UTC"),
                    "PHF": np.nan,
                },
                (
                    DayTimes.AFTERNOON,
                    MeasuringObjectMultiDirection.E,
                    MeasuringObjectMultiDirection.SW,
                    pd.Timestamp("2018-07-03 13:30:00+0000", tz="UTC"),
                ): {
                    "vph_amount": 1,
                    "vp15m_amount": 0,
                    "vp15m": pd.Timestamp("2018-07-03 13:30:00+0000", tz="UTC"),
                    "PHF": np.nan,
                },
                (
                    DayTimes.AFTERNOON,
                    MeasuringObjectMultiDirection.E,
                    MeasuringObjectMultiDirection.W,
                    pd.Timestamp("2018-07-03 13:30:00+0000", tz="UTC"),
                ): {
                    "vph_amount": 1,
                    "vp15m_amount": 1,
                    "vp15m": pd.Timestamp("2018-07-03 13:30:00+0000", tz="UTC"),
                    "PHF": np.nan,
                },
                (
                    DayTimes.AFTERNOON,
                    MeasuringObjectMultiDirection.NE,
                    "TOTAL",
                    pd.Timestamp("2018-07-03 13:30:00+0000", tz="UTC"),
                ): {
                    "vph_amount": 1,
                    "vp15m_amount": 0,
                    "vp15m": pd.Timestamp("2018-07-03 13:30:00+0000", tz="UTC"),
                    "PHF": np.nan,
                },
                (
                    DayTimes.AFTERNOON,
                    MeasuringObjectMultiDirection.NE,
                    MeasuringObjectMultiDirection.W,
                    pd.Timestamp("2018-07-03 13:30:00+0000", tz="UTC"),
                ): {
                    "vph_amount": 1,
                    "vp15m_amount": 0,
                    "vp15m": pd.Timestamp("2018-07-03 13:30:00+0000", tz="UTC"),
                    "PHF": np.nan,
                },
                (
                    DayTimes.AFTERNOON,
                    MeasuringObjectMultiDirection.S,
                    "TOTAL",
                    pd.Timestamp("2018-07-03 13:30:00+0000", tz="UTC"),
                ): {
                    "vph_amount": 1,
                    "vp15m_amount": 1,
                    "vp15m": pd.Timestamp("2018-07-03 13:30:00+0000", tz="UTC"),
                    "PHF": np.nan,
                },
                (
                    DayTimes.AFTERNOON,
                    MeasuringObjectMultiDirection.S,
                    MeasuringObjectMultiDirection.SE,
                    pd.Timestamp("2018-07-03 13:30:00+0000", tz="UTC"),
                ): {
                    "vph_amount": 1,
                    "vp15m_amount": 1,
                    "vp15m": pd.Timestamp("2018-07-03 13:30:00+0000", tz="UTC"),
                    "PHF": np.nan,
                },
                (
                    DayTimes.AFTERNOON,
                    MeasuringObjectMultiDirection.SE,
                    "TOTAL",
                    pd.Timestamp("2018-07-03 13:30:00+0000", tz="UTC"),
                ): {
                    "vph_amount": 1,
                    "vp15m_amount": 0,
                    "vp15m": pd.Timestamp("2018-07-03 13:30:00+0000", tz="UTC"),
                    "PHF": np.nan,
                },
                (
                    DayTimes.AFTERNOON,
                    MeasuringObjectMultiDirection.SE,
                    MeasuringObjectMultiDirection.SE,
                    pd.Timestamp("2018-07-03 13:30:00+0000", tz="UTC"),
                ): {
                    "vph_amount": 1,
                    "vp15m_amount": 0,
                    "vp15m": pd.Timestamp("2018-07-03 13:30:00+0000", tz="UTC"),
                    "PHF": np.nan,
                },
                (
                    DayTimes.EVENING,
                    "TOTAL",
                    "TOTAL",
                    pd.Timestamp("2018-07-03 17:00:00+0000", tz="UTC"),
                ): {
                    "vph_amount": 4,
                    "vp15m_amount": 2,
                    "vp15m": pd.Timestamp("2018-07-03 17:45:00+0000", tz="UTC"),
                    "PHF": 0.5,
                },
                (
                    DayTimes.EVENING,
                    MeasuringObjectMultiDirection.E,
                    "TOTAL",
                    pd.Timestamp("2018-07-03 17:00:00+0000", tz="UTC"),
                ): {
                    "vph_amount": 2,
                    "vp15m_amount": 1,
                    "vp15m": pd.Timestamp("2018-07-03 17:45:00+0000", tz="UTC"),
                    "PHF": np.nan,
                },
                (
                    DayTimes.EVENING,
                    MeasuringObjectMultiDirection.E,
                    MeasuringObjectMultiDirection.E,
                    pd.Timestamp("2018-07-03 17:00:00+0000", tz="UTC"),
                ): {
                    "vph_amount": 1,
                    "vp15m_amount": 1,
                    "vp15m": pd.Timestamp("2018-07-03 17:45:00+0000", tz="UTC"),
                    "PHF": np.nan,
                },
                (
                    DayTimes.EVENING,
                    MeasuringObjectMultiDirection.E,
                    MeasuringObjectMultiDirection.SE,
                    pd.Timestamp("2018-07-03 17:00:00+0000", tz="UTC"),
                ): {
                    "vph_amount": 1,
                    "vp15m_amount": 0,
                    "vp15m": pd.Timestamp("2018-07-03 17:45:00+0000", tz="UTC"),
                    "PHF": np.nan,
                },
                (
                    DayTimes.EVENING,
                    MeasuringObjectMultiDirection.NW,
                    "TOTAL",
                    pd.Timestamp("2018-07-03 17:00:00+0000", tz="UTC"),
                ): {
                    "vph_amount": 1,
                    "vp15m_amount": 0,
                    "vp15m": pd.Timestamp("2018-07-03 17:45:00+0000", tz="UTC"),
                    "PHF": np.nan,
                },
                (
                    DayTimes.EVENING,
                    MeasuringObjectMultiDirection.NW,
                    MeasuringObjectMultiDirection.E,
                    pd.Timestamp("2018-07-03 17:00:00+0000", tz="UTC"),
                ): {
                    "vph_amount": 1,
                    "vp15m_amount": 0,
                    "vp15m": pd.Timestamp("2018-07-03 17:45:00+0000", tz="UTC"),
                    "PHF": np.nan,
                },
                (
                    DayTimes.EVENING,
                    MeasuringObjectMultiDirection.S,
                    "TOTAL",
                    pd.Timestamp("2018-07-03 17:00:00+0000", tz="UTC"),
                ): {
                    "vph_amount": 1,
                    "vp15m_amount": 1,
                    "vp15m": pd.Timestamp("2018-07-03 17:45:00+0000", tz="UTC"),
                    "PHF": np.nan,
                },
                (
                    DayTimes.EVENING,
                    MeasuringObjectMultiDirection.S,
                    MeasuringObjectMultiDirection.SW,
                    pd.Timestamp("2018-07-03 17:00:00+0000", tz="UTC"),
                ): {
                    "vph_amount": 1,
                    "vp15m_amount": 1,
                    "vp15m": pd.Timestamp("2018-07-03 17:45:00+0000", tz="UTC"),
                    "PHF": np.nan,
                },
            },
            orient="index",
        )
        exp_df.index.names = ["leg", "origin", "destination", "vph"]

        pd.testing.assert_frame_equal(df, exp_df)

    def test_analysis_peak_hour_factor_with_no_data(self):
        """Test that an empty DataFrame is returned
        if the queryset does not point to any data"""
        df = (
            self.measurement.analyze_vehicles()
            .filter_end_date(datetime.datetime(2000, 1, 1, tzinfo=pytz.UTC))
            .peak_hour_factor(expand_with=["origin", "destination"], sub_totals=True)
        )
        self.assertTrue(df.empty)

    def test_analysis_aggregated(self):
        """Test aggregated data analysis"""
        series = self.measurement.analyze_vehicles(
            vehicle_groups={
                MeasuringObjectVehicleClass.VEHICLE_GROUP_1: VehicleGroup(
                    "group1",
                    [
                        MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW,
                        MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW,
                    ],
                ),
                MeasuringObjectVehicleClass.VEHICLE_GROUP_2: VehicleGroup(
                    "group2",
                    [
                        MeasuringObjectVehicleClass.CAR,
                        MeasuringObjectVehicleClass.CAR_W_TRAILER,
                    ],
                ),
            }
        ).aggregated(
            "amount",
            "vmin",
            "vmax",
            "vavg",
            "v_percentiles",
            "v_intervals",
            "amount_vehicle_classes",
        )

        pd.testing.assert_series_equal(
            series,
            pd.Series(
                {
                    "amount": 20.0,
                    "vmin": 39.0,
                    "vmax": 59.0,
                    "vavg": 50.7,
                    "v15": 43.85,
                    "v50": 51.5,
                    "v85": 56.0,
                    "10 km/h": 0.00,
                    "20 km/h": 0.00,
                    "30 km/h": 0.00,
                    "40 km/h": 2.00,
                    "50 km/h": 7.00,
                    "60 km/h": 11.00,
                    "70 km/h": 0.00,
                    "80 km/h": 0.00,
                    "90 km/h": 0.00,
                    "100 km/h": 0.00,
                    "110 km/h": 0.00,
                    ">110 km/h": 0.00,
                    MeasuringObjectVehicleClass.CAR: 12.0,
                    MeasuringObjectVehicleClass.BICYCLE: 0.0,
                    MeasuringObjectVehicleClass.MOTORBIKE: 1.0,
                    MeasuringObjectVehicleClass.CAR_W_TRAILER: 0.0,
                    MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW: 1.0,
                    MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW: 1.0,
                    MeasuringObjectVehicleClass.TRUCK: 3.0,
                    MeasuringObjectVehicleClass.TRUCK_W_TRAILER: 0.0,
                    MeasuringObjectVehicleClass.SEMI_TRAILER_TRUCK: 0.0,
                    MeasuringObjectVehicleClass.BUS: 2.0,
                    MeasuringObjectVehicleClass.PEDESTRIAN: 0.0,
                    MeasuringObjectVehicleClass.TRAIN: 0.0,
                    MeasuringObjectVehicleClass.RIDER: 0.0,
                    MeasuringObjectVehicleClass.PASSENGER_CAR: 0.0,
                    MeasuringObjectVehicleClass.LIGHT_TRUCK: 0.0,
                    MeasuringObjectVehicleClass.SINGLE_UNIT_TRUCK: 0.0,
                    MeasuringObjectVehicleClass.COMBINATION_UNIT_TRUCK: 0.0,
                    MeasuringObjectVehicleClass.VEHICLE_GROUP_1: 2.0,
                    MeasuringObjectVehicleClass.VEHICLE_GROUP_2: 12.0,
                }
            ),
        )

    def test_analysis_aggregated_with_no_data(self):
        """Test that an empty DataFrame is returned
        if the queryset does not point to any data"""
        series = (
            self.measurement.analyze_vehicles()
            .filter_end_date(datetime.datetime(2000, 1, 1, tzinfo=pytz.UTC))
            .aggregated(
                "amount",
                "vmin",
                "vmax",
                "vavg",
                "v_percentiles",
                "v_intervals",
                "amount_vehicle_classes",
                nan=None,
            )
        )

        pd.testing.assert_series_equal(
            series,
            pd.Series(
                {
                    "amount": 0.0,
                    "vmin": None,
                    "vmax": None,
                    "vavg": None,
                    "v15": None,
                    "v50": None,
                    "v85": None,
                    "10 km/h": None,
                    "20 km/h": None,
                    "30 km/h": None,
                    "40 km/h": None,
                    "50 km/h": None,
                    "60 km/h": None,
                    "70 km/h": None,
                    "80 km/h": None,
                    "90 km/h": None,
                    "100 km/h": None,
                    "110 km/h": None,
                    ">110 km/h": None,
                    **{
                        vc: 0.0 for vc in MeasuringObjectVehicleClass.all_without_groups
                    },
                },
                dtype=object,
            ),
        )


class ArgosMeasurementDataSetModelTests(TestCase):
    def test_get_speed(self):
        speed = ArgosMeasurementDataSet.get_speed(
            distance_map={frozenset(("A", "B")): 5},
            origin="A",
            destination="B",
            origin_ts=datetime.datetime(2020, 6, 15, 12, 0, 1, 300000, tzinfo=pytz.UTC),
            destination_ts=datetime.datetime(
                2020, 6, 15, 12, 0, 2, 123000, tzinfo=pytz.UTC
            ),
        )
        self.assertEqual(speed, 22)

    def test_update_from_data_source(self):
        data_set = ArgosMeasurementFactory(
            data_set__port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_EKZ_WEIDEN],
            data_set__distances=[ArgosDistance(**d) for d in DISTANCES_EKZ_WEIDEN],
            data_set__polygons=[ArgosPolygon(**polygon) for polygon in SAMPLE_POLYGONS],
            data_set__directions=[],
        ).data_set
        data_source_mock = mock.Mock()
        data_source_mock.load_raw_data_records.return_value = [
            {
                "origin_ts": datetime.datetime(2020, 6, 15, 12, 0, 1, tzinfo=pytz.UTC),
                "destination_ts": datetime.datetime(
                    2020, 6, 15, 12, 0, 2, 209150, tzinfo=pytz.UTC
                ),
                "origin": "A",
                "destination": "B",
                "vehicle_class": MeasuringObjectVehicleClass.CAR,
                "qualifier": 90,
                "stations": None,
            },
            {
                "origin_ts": datetime.datetime(2020, 6, 12, 12, 0, 3, tzinfo=pytz.UTC),
                "destination_ts": datetime.datetime(
                    2020, 6, 12, 12, 0, 3, 990000, tzinfo=pytz.UTC
                ),
                "origin": "P1",
                "destination": "P2",
                "vehicle_class": MeasuringObjectVehicleClass.PEDESTRIAN,
                "qualifier": 90,
            },
        ]
        with mock.patch(
            target="measuring.models.ArgosMeasurementDataSet.update_data_from_measurement_records"
        ) as update_from_data_source_mock:
            with mock.patch(
                target="measuring.models.ArgosMeasurementDataSet.data_source",
                new_callable=mock.PropertyMock,
                return_value=data_source_mock,
            ):
                data_set.update_from_data_source()

        update_from_data_source_mock.assert_called_with(
            [
                {
                    "timestamp": datetime.datetime(
                        2020, 6, 15, 12, 0, 1, tzinfo=pytz.UTC
                    ),
                    "origin_id": 1,
                    "destination_id": 2,
                    "vehicle_class": MeasuringObjectVehicleClass.CAR,
                    "speed": 60,
                    "qualifier": 90,
                    "object_id": 1,
                    "pedestrian_stations_ids": None,
                },
                {
                    "timestamp": datetime.datetime(
                        2020, 6, 12, 12, 0, 3, tzinfo=pytz.UTC
                    ),
                    "origin_id": 1,
                    "destination_id": 2,
                    "vehicle_class": MeasuringObjectVehicleClass.PEDESTRIAN,
                    "speed": None,
                    "qualifier": 90,
                    "object_id": 2,
                    "pedestrian_stations_ids": None,
                },
            ],
            is_speed_measured=True,
        )

    def test_update_directions_from_port_lines(self):
        data_set = ArgosMeasurementFactory(
            data_set__port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_EKZ_WEIDEN],
            data_set__directions=[],
        ).data_set
        data_set.update_directions_from_port_lines()
        self.assertEqual(
            data_set.directions,
            [MeasuringObjectMultiDirection.SE, MeasuringObjectMultiDirection.NW],
        )

    def test_update_data_from_measurement_records(self):
        data_start = datetime.datetime(2020, 6, 15, 12, 0, 1, tzinfo=pytz.UTC)
        data_end = datetime.datetime(2020, 6, 15, 12, 3, 12, tzinfo=pytz.UTC)
        data_set = ArgosMeasurementFactory(
            data_set=True, data_set__data_start=data_start, data_set__data_end=data_end
        ).data_set
        measurement_records = [
            {
                "timestamp": datetime.datetime(2020, 6, 15, 12, 0, 1, tzinfo=pytz.UTC),
                "origin_id": 1,
                "destination_id": 2,
                "vehicle_class": MeasuringObjectVehicleClass.CAR,
                "speed": 37.0,
            },
            {
                "timestamp": datetime.datetime(2020, 6, 15, 12, 3, 12, tzinfo=pytz.UTC),
                "origin_id": 2,
                "destination_id": 1,
                "vehicle_class": MeasuringObjectVehicleClass.TRUCK,
                "speed": 24.0,
            },
        ]
        data_set.update_data_from_measurement_records(
            measurement_records=measurement_records,
            is_speed_measured=True,
            default_qualifier=0.9,
        )
        self.assertEqual(
            data_set.data_start,
            datetime.datetime(2020, 6, 15, 12, 0, 1, tzinfo=pytz.UTC),
        )
        self.assertEqual(
            data_set.data_end,
            datetime.datetime(2020, 6, 15, 12, 3, 12, tzinfo=pytz.UTC),
        )
        self.assertEqual(data_set.data_count, 2)
        self.assertEqual(data_set.data_is_speed_measured, True)
        measured_object_values = list(
            data_set.terminated_uploaded_measurement_objs.values(
                "sampled_time",
                "origin_id",
                "destination_id",
                "vehicle_class",
                "speed",
            )
        )
        exp_measured_object_values = [
            dict(
                **{key: value for key, value in record.items() if key != "timestamp"},
                sampled_time=datetime.datetime(2020, 6, 15, 12, 0, 0, tzinfo=pytz.UTC),
            )
            for record in measurement_records
        ]
        self.assertEqual(measured_object_values, exp_measured_object_values)

    def test_update_from_data_source_with_od_filters(self):
        data_set = ArgosMeasurementFactory(
            data_set__port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_EKZ_WEIDEN],
            data_set__distances=[ArgosDistance(**d) for d in DISTANCES_EKZ_WEIDEN],
            data_set__polygons=[ArgosPolygon(**polygon) for polygon in SAMPLE_POLYGONS],
            data_set__od_filters=[
                ArgosODFilter(
                    from_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[0]).line,
                    to_port_line=ArgosPortLine(**PORT_LINES_EKZ_WEIDEN[1]).line,
                ),
                ArgosODFilter(
                    from_polygon=ArgosPolygon(**SAMPLE_POLYGONS[0]),
                    to_polygon=ArgosPolygon(**SAMPLE_POLYGONS[1]),
                ),
            ],
            data_set__directions=[],
        ).data_set
        data_source_mock = mock.Mock()
        data_source_mock.load_raw_data_records.return_value = [
            {
                "origin_ts": datetime.datetime(2020, 6, 15, 12, 0, 3, tzinfo=pytz.UTC),
                "destination_ts": datetime.datetime(
                    2020, 6, 15, 12, 0, 3, 990000, tzinfo=pytz.UTC
                ),
                "origin": "A",
                "destination": "B",
                "vehicle_class": MeasuringObjectVehicleClass.CAR,
                "qualifier": 90,
                "stations": None,
            },
            {
                "origin_ts": datetime.datetime(
                    2020, 6, 15, 12, 0, 14, 564300, tzinfo=pytz.UTC
                ),
                "destination_ts": datetime.datetime(
                    2020, 6, 15, 12, 0, 15, 223333, tzinfo=pytz.UTC
                ),
                "origin": "B",
                "destination": "A",
                "vehicle_class": MeasuringObjectVehicleClass.CAR,
                "qualifier": 90,
                "stations": None,
            },
            {
                "origin_ts": datetime.datetime(
                    2020, 6, 15, 12, 0, 16, 100000, tzinfo=pytz.UTC
                ),
                "destination_ts": datetime.datetime(
                    2020, 6, 15, 12, 0, 16, 992345, tzinfo=pytz.UTC
                ),
                "origin": "B",
                "destination": "A",
                "vehicle_class": MeasuringObjectVehicleClass.TRUCK,
                "qualifier": 90,
                "stations": None,
            },
            {
                "origin_ts": datetime.datetime(2020, 6, 12, 12, 0, 3, tzinfo=pytz.UTC),
                "destination_ts": datetime.datetime(
                    2020, 6, 12, 12, 0, 3, 990000, tzinfo=pytz.UTC
                ),
                "origin": "P1",
                "destination": "P2",
                "vehicle_class": MeasuringObjectVehicleClass.PEDESTRIAN,
                "qualifier": 90,
            },
            {
                "origin_ts": datetime.datetime(
                    2020, 6, 12, 12, 0, 14, 564300, tzinfo=pytz.UTC
                ),
                "destination_ts": datetime.datetime(
                    2020, 6, 12, 12, 0, 15, 223333, tzinfo=pytz.UTC
                ),
                "origin": "P2",
                "destination": "P1",
                "vehicle_class": MeasuringObjectVehicleClass.PEDESTRIAN,
                "qualifier": 90,
            },
        ]
        with mock.patch(
            target="measuring.models.ArgosMeasurementDataSet.update_data_from_measurement_records"
        ) as update_from_data_source_mock:
            with mock.patch(
                target="measuring.models.ArgosMeasurementDataSet.data_source",
                new_callable=mock.PropertyMock,
                return_value=data_source_mock,
            ):
                data_set.update_from_data_source()

        update_from_data_source_mock.assert_called_with(
            [
                {
                    "timestamp": datetime.datetime(
                        2020, 6, 15, 12, 0, 3, tzinfo=pytz.UTC
                    ),
                    "origin_id": 1,
                    "destination_id": 2,
                    "vehicle_class": MeasuringObjectVehicleClass.CAR,
                    "speed": 73,
                    "qualifier": 90,
                    "object_id": 1,
                    "pedestrian_stations_ids": None,
                },
                {
                    "timestamp": datetime.datetime(
                        2020, 6, 12, 12, 0, 3, tzinfo=pytz.UTC
                    ),
                    "origin_id": 1,
                    "destination_id": 2,
                    "vehicle_class": MeasuringObjectVehicleClass.PEDESTRIAN,
                    "speed": None,
                    "qualifier": 90,
                    "object_id": 4,
                    "pedestrian_stations_ids": None,
                },
            ],
            is_speed_measured=True,
        )

    def test_update_data_from_empty_measurement_records(self):
        data_start = datetime.datetime(2020, 6, 15, 12, 0, 1, 300000, tzinfo=pytz.UTC)
        data_end = datetime.datetime(2020, 6, 16, 12, 0, 1, 300000, tzinfo=pytz.UTC)

        data_set = ArgosMeasurementFactory(
            data_set__data_count=10,
            data_set__data_start=data_start,
            data_set__data_end=data_end,
        ).data_set
        measurement_records = []
        data_set.update_data_from_measurement_records(
            measurement_records=measurement_records,
            is_speed_measured=False,
            default_qualifier=90,
        )
        self.assertEqual(data_set.data_start, data_start)
        self.assertEqual(data_set.data_end, data_end)
        self.assertEqual(data_set.data_count, 0)
        self.assertEqual(data_set.data_is_speed_measured, False)
        measured_object_values = list(data_set.measurement_objects.values())
        self.assertEqual(measured_object_values, [])

    def test_counting_complete_function(self):
        """
        Test to check the functionality of is_counting_complete function.
        This should be updated explicitly when the time deltas for streamed
        measurements are updated in settings_base.py
        """
        # File-upload-based measurement
        # noinspection PyTypeChecker
        data_set: ArgosMeasurementDataSet = ArgosMeasurementFactory(
            data_set__data_start=timezone.now() - datetime.timedelta(days=1),
            data_set__data_end=timezone.now(),
        ).data_set
        self.assertTrue(data_set.is_counting_complete)

        # Complete streamed measurement
        # noinspection PyTypeChecker
        data_set: ArgosMeasurementDataSet = ArgosMeasurementFactory(
            data_set__is_streamed=True,
            data_set__is_endless=False,
            data_set__data_start=timezone.now() - datetime.timedelta(days=2),
            data_set__data_end=timezone.now() - datetime.timedelta(days=1),
        ).data_set
        self.assertTrue(data_set.is_counting_complete)
        # Incomplete streamed measurement
        # noinspection PyTypeChecker
        data_set: ArgosMeasurementDataSet = ArgosMeasurementFactory(
            data_set__is_streamed=True,
            data_set__is_endless=False,
            data_set__data_start=timezone.now() - datetime.timedelta(days=2),
            data_set__data_end=timezone.now(),
        ).data_set
        self.assertFalse(data_set.is_counting_complete)

        # Complete live measurement
        # noinspection PyTypeChecker
        data_set: ArgosMeasurementDataSet = ArgosMeasurementFactory(
            data_set__is_streamed=True,
            data_set__is_endless=True,
            data_set__data_start=timezone.now() - datetime.timedelta(days=2),
            data_set__data_end=timezone.now() - datetime.timedelta(days=1),
        ).data_set
        self.assertTrue(data_set.is_counting_complete)
        # Incomplete live measurement
        # noinspection PyTypeChecker
        data_set: ArgosMeasurementDataSet = ArgosMeasurementFactory(
            data_set__is_streamed=True,
            data_set__is_endless=True,
            data_set__data_start=timezone.now() - datetime.timedelta(days=2),
            data_set__data_end=timezone.now(),
        ).data_set
        self.assertFalse(data_set.is_counting_complete)


class ArgosMeasurementUploadModelTests(TestCase):
    def setUp(self) -> None:
        self.base_file_path = os.path.join(
            os.path.dirname(__file__), "../importing/tests/"
        )
        self.mauspfad_port_lines = [ArgosPortLine(**pl) for pl in PORT_LINES_MAUSPFAD]
        self.weiden_port_lines = [ArgosPortLine(**pl) for pl in PORT_LINES_EKZ_WEIDEN]
        measurement = ArgosMeasurementFactory(
            data_set__data_source_type=ArgosMeasurementUpload.DATA_SOURCE_TYPE,
            upload__tracking_results_file__from_path=os.path.join(
                self.base_file_path, "motresults.csv"
            ),
            upload__counting_results_file__data="\n".join(
                [
                    (
                        "1970-01-01 00:01:23.234+0000,Charlie,1970-01-01"
                        " 00:01:25.865+0000,Bravo,car,100"
                    ),
                    (
                        "1970-01-01 00:01:24.543+0000,Delta,1970-01-01"
                        " 00:01:26.934+0000,Alpha,car,100"
                    ),
                    (
                        "1970-01-03 00:01:24.000+0000,Delta,1970-01-03"
                        " 00:01:26.000+0000,Alpha,car,100"
                    ),
                ]
            ),
            upload__configuration_file__from_path=os.path.join(
                self.base_file_path, "mauspfad/configuration.xml"
            ),
            upload__measurement_time=datetime.datetime(
                2018, 9, 27, 14, 10, tzinfo=pytz.utc
            ),
            upload__configuration_parsed=ArgosTrackCountingConfig(
                self.mauspfad_port_lines
            ),
        )
        data_set = measurement.data_set
        self.upload: ArgosMeasurementUpload = data_set.data_source

    def test_run_counting(self):
        # Patching randrange is necessary to get deterministic results from the
        # partner guessing.
        # It is currently deactivated but is planned to be activated in the future.
        with mock.patch("random.randrange", return_value=50):
            self.upload.run_counting(
                port_lines=[ArgosPortLine(**pl) for pl in PORT_LINES_MAUSPFAD]
            )
        with self.upload.counting_results_file.open("r") as f:
            counting_file_content = f.read()

        self.assertEqual(
            '1970-01-01 00:00:32.088000+0000,"D",1970-01-01'
            ' 00:00:33.828000+0000,"A",car,0.894,,0,\n1970-01-01'
            ' 00:00:28.885000+0000,"D",1970-01-01'
            ' 00:00:35.089000+0000,"C",car,0.876,,0,\n1970-01-01'
            ' 00:00:34.687000+0000,"D",1970-01-01'
            ' 00:00:36.686000+0000,"A",car,0.783,,0,\n1970-01-01'
            ' 00:00:36.429000+0000,"D",1970-01-01'
            ' 00:00:38.686000+0000,"A",car,0.82,,0,\n1970-01-01'
            ' 00:00:38.348000+0000,"D",1970-01-01'
            ' 00:00:39.820000+0000,"A",car,0.756,,0,\n1970-01-01'
            ' 00:00:38.160000+0000,"D",1970-01-01'
            ' 00:00:40.479000+0000,"A",car,0.854,,0,\n1970-01-01'
            ' 00:00:42.081000+0000,"D",1970-01-01'
            ' 00:00:43.690000+0000,"A",car,0.948,,0,\n1970-01-01'
            ' 00:00:43.751000+0000,"D",1970-01-01'
            ' 00:00:45.759000+0000,"A",transporter-cargo,0.813,,0,\n1970-01-01'
            ' 00:00:44.886000+0000,"D",1970-01-01'
            ' 00:00:46.680000+0000,"A",transporter-cargo,0.837,,0,\n1970-01-01'
            ' 00:00:45.946000+0000,"D",1970-01-01'
            ' 00:00:47.686000+0000,"A",car,0.84,,0,\n1970-01-01'
            ' 00:00:47.418000+0000,"C",1970-01-01'
            ' 00:00:50.951000+0000,"D",car,0.829,,0,\n1970-01-01'
            ' 00:00:48.684000+0000,"B",1970-01-01'
            ' 00:00:52.484000+0000,"C",car,0.844,,0,\n1970-01-01'
            ' 00:00:53.749000+0000,"B",1970-01-01'
            ' 00:00:59.160000+0000,"A",car,0.894,,0,\n1970-01-01'
            ' 00:00:51.571000+0000,"B",1970-01-01'
            ' 00:01:00.681000+0000,"C",car,0.93,,0,\n1970-01-01'
            ' 00:00:54.280000+0000,"B",1970-01-01'
            ' 00:00:57.418000+0000,"C",car,0.86,,0,\n1970-01-01'
            ' 00:00:59.160000+0000,"B",1970-01-01'
            ' 00:01:01.817000+0000,"C",car,0.764,,0,',
            counting_file_content,
        )

    def test_run_counting_raises_if_tracking_results_file_is_broken(self):
        self.upload.tracking_results_file = "path_not_exists"
        with self.assertRaises(ArgosMeasurementUploadBrokenMotFileException) as cm:
            self.upload.run_counting(port_lines=self.mauspfad_port_lines)
        self.assertEqual(cm.exception.upload, self.upload)

    def test_run_counting_raises_if_tracking_results_file_is_invalid(self):
        self.upload.tracking_results_file.save(
            "motresults.csv", ContentFile("", "motresults.csv"), save=False
        )
        with self.assertRaises(ArgosMeasurementTrackCountingFailed) as cm:
            self.upload.run_counting(port_lines=self.mauspfad_port_lines)
        self.assertEqual(cm.exception.upload, self.upload)

    def test_run_counting_raises_if_tracking_results_file_has_no_records(self):
        self.upload.tracking_results_file.save(
            "motresults.csv",
            ContentFile("header_field,header_field2,...", "motresults.csv"),
            save=False,
        )
        self.upload.run_counting(port_lines=self.mauspfad_port_lines)
        with self.upload.counting_results_file.open("r") as f:
            counting_file_content = f.read()

        self.assertEqual(
            "",
            counting_file_content,
        )

    def test_parse_counting_data(self):
        parsed_data = list(self.upload.parse_counting_data())
        exp_data = [
            {
                "origin_ts": datetime.datetime(
                    2018, 9, 27, 14, 11, 23, 234000, tzinfo=pytz.utc
                ),
                "destination_ts": datetime.datetime(
                    2018, 9, 27, 14, 11, 25, 865000, tzinfo=pytz.utc
                ),
                "origin": "Charlie",
                "destination": "Bravo",
                "vehicle_class": ArgosVehicleClasses.CAR,
                "qualifier": 1.0,
                "stations": None,
            },
            {
                "origin_ts": datetime.datetime(
                    2018, 9, 27, 14, 11, 24, 543000, tzinfo=pytz.utc
                ),
                "destination_ts": datetime.datetime(
                    2018, 9, 27, 14, 11, 26, 934000, tzinfo=pytz.utc
                ),
                "origin": "Delta",
                "destination": "Alpha",
                "vehicle_class": ArgosVehicleClasses.CAR,
                "qualifier": 1.0,
                "stations": None,
            },
            {
                "origin_ts": datetime.datetime(
                    2018, 9, 29, 14, 11, 24, tzinfo=pytz.utc
                ),
                "destination_ts": datetime.datetime(
                    2018, 9, 29, 14, 11, 26, tzinfo=pytz.utc
                ),
                "origin": "Delta",
                "destination": "Alpha",
                "vehicle_class": ArgosVehicleClasses.CAR,
                "qualifier": 1.0,
                "stations": None,
            },
        ]

        self.assertEqual(parsed_data, exp_data)

    def test_parse_counting_data_raises_if_counting_results_file_is_broken(self):
        self.upload.counting_results_file = "path_not_exists"
        with self.assertRaises(ArgosMeasurementUploadBrokenCountingFileException) as cm:
            list(self.upload.parse_counting_data())
        self.assertEqual(cm.exception.upload, self.upload)

    def _test_load_raw_data_records_runs_counting(
        self, count_tracks_mock, port_lines=None
    ):
        self.assertEqual(
            list(self.upload.load_raw_data_records(port_lines=port_lines)), []
        )
        count_tracks_mock.assert_called_once_with(
            f_tracking_results=mock.ANY,
            counting_config=ArgosTrackCountingConfig(lines=port_lines, pd_polygons=[]),
            counting_status_cb=None,
            force_old_counting=False,
            publish_incomplete_tracks=False,
        )
        self.assertNotEqual(self.upload.counting_results_file, "")

    @mock.patch("measuring.importing.argos.ArgosTrackingResultProcessor.count_tracks")
    def test_load_raw_data_records_runs_counting_if_counting_results_file_not_exists(
        self, count_tracks_mock
    ):
        """Test that counting runs when counting results file does not exist."""
        self.upload.counting_results_file = ""
        self._test_load_raw_data_records_runs_counting(
            count_tracks_mock, port_lines=self.mauspfad_port_lines
        )

    @mock.patch("measuring.importing.argos.ArgosTrackingResultProcessor.count_tracks")
    def test_load_raw_data_records_runs_counting_if_port_lines_not_changed(
        self, count_tracks_mock
    ):
        """Test that counting runs when port lines changed."""
        self._test_load_raw_data_records_runs_counting(
            count_tracks_mock, port_lines=self.weiden_port_lines
        )

    @mock.patch("measuring.importing.argos.ArgosTrackingResultProcessor.count_tracks")
    def test_load_raw_data_records_does_not_run_counting(self, count_tracks_mock):
        """Test that counting not runs when counting results files exists
        and port lines not changed."""
        self.assertNotEqual(
            len(
                list(
                    self.upload.load_raw_data_records(
                        port_lines=self.mauspfad_port_lines
                    )
                )
            ),
            0,
        )
        count_tracks_mock.assert_not_called()

    @mock.patch("measuring.importing.argos.ArgosDataFileParser.parse")
    @mock.patch("measuring.importing.argos.ArgosTrackingResultProcessor.count_tracks")
    def test_load_raw_records_ret_empty_res_if_p_lines_and_counting_file_are_missing(
        self, count_tracks_mock, parse_mock
    ):
        """Test that just an empty result is returned when counting results files
        not exists and port lines are not provided."""
        self.upload.counting_results_file = ""
        self.assertEqual(self.upload.load_raw_data_records(port_lines=None), [])
        count_tracks_mock.assert_not_called()
        parse_mock.assert_not_called()

    def test_to_measurement_file(self):
        snapshot_f_path = os.path.join(self.base_file_path, "mauspfad/snapshot.jpg")
        with open(snapshot_f_path, "rb") as snapshot_f:
            self.upload.data_set.snapshot.save(
                "snapshot.jpg", File(snapshot_f, "snapshot.jpg")
            )

        self.upload.data_set.port_lines = [
            ArgosPortLine(**pl) for pl in PORT_LINES_MAUSPFAD
        ]

        measurement_f = io.BytesIO()
        self.upload.to_measurement_file(measurement_f)
        measurement_f.seek(0)

        measurement_file_obj = ArgosMeasurementFileParser.parse_envelope(
            measurement_f, allow_missing_signature=True
        )
        self.assertEqual(
            measurement_file_obj.envelope.time, self.upload.measurement_time
        )
        self.assertEqual(measurement_file_obj.envelope.location, self.upload.name)
        self.assertEqual(
            measurement_file_obj.envelope.serial,
            self.upload.measuring_instrument.serial,
        )
        self.assertEqual(measurement_file_obj.verify("", ""), True)
        snapshot_f, _ = measurement_file_obj.extract_snapshot_file()
        self.assertEqual(len(snapshot_f.read()), 223437)
        snapshot_f.close()

        configuration_f, _ = measurement_file_obj.extract_configuration_file()
        # Despite using docker on Windows systems the file is extracted
        # with CR+LF whereas on linux systems it is extracted with just LF?
        self.assertEqual(len(configuration_f.read().replace(b"\r\n", b"\n")), 3042)
        configuration_f.close()

        tracking_results_f, _ = measurement_file_obj.extract_tracking_results_file()
        # Despite using docker on Windows systems the file is extracted
        # with CR+LF whereas on linux systems it is extracted with just LF?
        self.assertTrue(
            117790 <= len(tracking_results_f.read().replace(b"\r\n", b"\n")) <= 117800
        )
        tracking_results_f.close()

        counting_results_f, _ = measurement_file_obj.extract_data_file()
        self.assertEqual(len(counting_results_f.read()), 235)
        counting_results_f.close()


class TestSignalHandlers(TestCase):
    def test_create_measuring_site_if_not_exists_no_changes(self):
        creator = CustomerUserFactory()
        measuring_site = MeasuringSiteFactory(creator=creator)
        create_kwargs = dict(
            measuring_site=measuring_site,
            creator=creator,
            owner=creator.organization,
            coordinates=measuring_site.coordinates,
        )
        measurement = ArgosMeasurement.objects.create(**create_kwargs)

        measuring_site_count = MeasuringSite.objects.count()

        create_measuring_site_if_not_exists(ArgosMeasurement, measurement)

        self.assertEqual(measuring_site_count, MeasuringSite.objects.count())

    def test_create_measuring_site_if_not_exists_no_relevant_changes(self):
        creator = CustomerUserFactory()
        creator2 = CustomerUserFactory()
        measuring_site = MeasuringSiteFactory(creator=creator)
        create_kwargs = dict(
            measuring_site=measuring_site,
            creator=creator,
            owner=creator.organization,
            coordinates=measuring_site.coordinates,
        )
        measurement = ArgosMeasurement.objects.create(**create_kwargs)

        measuring_site_count = MeasuringSite.objects.count()

        create_measuring_site_if_not_exists(ArgosMeasurement, measurement)

        measurement.creator = creator2
        measurement.save()

        create_measuring_site_if_not_exists(ArgosMeasurement, measurement)

        self.assertEqual(measuring_site_count, MeasuringSite.objects.count())

    def test_create_measuring_site_if_not_exists_owner_changes(self):
        creator = CustomerUserFactory()
        creator2 = CustomerUserFactory()
        measuring_site = MeasuringSiteFactory(creator=creator)
        MeasuringSiteFactory(creator=creator2)
        create_kwargs = dict(
            measuring_site=measuring_site,
            creator=creator,
            owner=creator.organization,
            coordinates=measuring_site.coordinates,
        )
        measurement = ArgosMeasurement.objects.create(**create_kwargs)

        measuring_site_count = MeasuringSite.objects.count()

        create_measuring_site_if_not_exists(ArgosMeasurement, measurement)

        measurement.owner = creator2.organization
        measurement.save()

        create_measuring_site_if_not_exists(ArgosMeasurement, measurement)

        self.assertNotEqual(measuring_site_count, MeasuringSite.objects.count())
