# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import datetime
import json
import os
import sys
import tempfile
import typing
from io import StringIO
from unittest import mock

import pytz
import responses
from django.conf import settings
from django.contrib.gis.geos import Point
from django.core import management
from django.core.management import CommandError
from django.test import TestCase
from PIL import Image
from rest_framework.reverse import reverse

from accounts.tests.factory import CustomerUserFactory, DistributorUserFactory
from measuring.configuration.argosconfigfile import (
    ArgosConfigDecryptException,
    ArgosConfigFileEncrypt,
)
from measuring.exceptions import MeasurementUploadAlreadyExistsException
from measuring.importing.base import ParserError
from measuring.importing.tests.parsed_configs import PARSED_CONFIG_UNI_MENSA_1_2_0
from measuring.managers import ArgosMeasurementManager
from measuring.models import ArgosMeasurement
from measuring.tests.factory import MeasuringInstrumentFactory, MeasuringSiteFactory
from measuring.utils.datastructures import (
    MeasuringObjectMultiDirection,
    MeasuringObjectVehicleClass,
)
from organizations.utils import get_default_distributor
from utils.encryption import generate_rsa_private_key, generate_rsa_private_key_encoded
from utils.tests import APIClientUploadFileMixin


class ImportArgosMeasurementCommandTest(TestCase):

    def setUp(self):
        self.data_file = tempfile.NamedTemporaryFile(mode="r")

    def test_simple_call(self):
        snapshot_file = tempfile.NamedTemporaryFile()
        Image.new("RGB", size=(50, 50)).save(snapshot_file, "PNG")
        measuring_instrument = MeasuringInstrumentFactory()
        measuring_site = MeasuringSiteFactory()
        measurement_mock = mock.Mock(spec=ArgosMeasurement)

        with mock.patch.object(
            ArgosMeasurementManager, "create", autospec=True
        ) as create_measurement_mock:
            create_measurement_mock.return_value = measurement_mock
            management.call_command(
                "importargosmeasurementfile",
                "--file",
                self.data_file.name,
                # optional
                "--measuring-site",
                measuring_site.id,
                "--creator",
                measuring_site.creator.id,
                "--directions",
                "S",
                "E",
                "W",
                "N",
                "SW",
                "--direction-names",
                "S=South",
                "N=North",
                "E=East",
                "W=West",
                "--instrument-serial",
                measuring_instrument.serial,
                "--snapshot",
                snapshot_file.name,
                "--measuring-site-name",
                "Test Site",
                "--download-static-map",
                "--no-import-tracks",
            )

        create_measurement_mock.assert_called_once_with(
            mock.ANY,  # https://bugs.python.org/issue32092
            coordinates=None,
            creator=measuring_site.creator,
            owner=None,
            measuring_site=measuring_site,
            measuring_site_kwargs={"name": "Test Site", "download_static_map": True},
            direction_names={
                MeasuringObjectMultiDirection.S: "South",
                MeasuringObjectMultiDirection.N: "North",
                MeasuringObjectMultiDirection.E: "East",
                MeasuringObjectMultiDirection.W: "West",
            },
        )

        measurement_mock.import_data_set_from_measurement_file.assert_called_once_with(
            mock.ANY,
            creator=measuring_site.creator,
            directions=[
                MeasuringObjectMultiDirection.S,
                MeasuringObjectMultiDirection.E,
                MeasuringObjectMultiDirection.W,
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.SW,
            ],
            measuring_instrument=measuring_instrument,
            snapshot_f=mock.ANY,
            import_tracks=False,
        )

        self.assertEqual(
            measurement_mock.import_data_set_from_measurement_file.call_args[0][0].name,
            os.path.basename(self.data_file.name),
        )
        self.assertEqual(
            measurement_mock.import_data_set_from_measurement_file.call_args[1][
                "snapshot_f"
            ].name,
            os.path.basename(snapshot_file.name),
        )

        self.data_file.close()
        snapshot_file.close()

    def test_measurement_already_exists(self):
        measuring_site = MeasuringSiteFactory()
        measurement_exists_exc = MeasurementUploadAlreadyExistsException(
            upload=mock.MagicMock(),
            f=mock.MagicMock(),
            measuring_instrument=mock.MagicMock(),
            start=mock.MagicMock(),
            measurement_id=0,
        )
        with self.assertRaises(CommandError) as command_exc_ctx:
            with mock.patch.object(
                ArgosMeasurement,
                "import_data_set_from_measurement_file",
                autospec=True,
                side_effect=measurement_exists_exc,
            ):
                management.call_command(
                    "importargosmeasurementfile",
                    "--file",
                    self.data_file.name,
                    "--measuring-site",
                    measuring_site.id,
                    "--creator",
                    measuring_site.creator.id,
                )

        self.assertEqual(str(command_exc_ctx.exception), str(measurement_exists_exc))

    def test_measurement_parser_error(self):
        measuring_site = MeasuringSiteFactory()
        parser_error_exc = ParserError()
        with self.assertRaises(CommandError) as command_exc_ctx:
            with mock.patch.object(
                ArgosMeasurement,
                "import_data_set_from_measurement_file",
                autospec=True,
                side_effect=parser_error_exc,
            ):
                management.call_command(
                    "importargosmeasurementfile",
                    "--file",
                    self.data_file.name,
                    "--measuring-site",
                    measuring_site.id,
                    "--creator",
                    measuring_site.creator.id,
                )

        self.assertEqual(str(command_exc_ctx.exception), str(parser_error_exc))

    def test_call_without_creator(self):
        superuser = DistributorUserFactory(is_superuser=True)
        measuring_site = MeasuringSiteFactory(creator=superuser)
        measurement_mock = mock.Mock(spec=ArgosMeasurement)
        with mock.patch.object(
            ArgosMeasurementManager, "create", autospec=True
        ) as create_measurement_mock:
            create_measurement_mock.return_value = measurement_mock
            management.call_command(
                "importargosmeasurementfile",
                "--file",
                self.data_file.name,
                "--measuring-site",
                measuring_site.id,
            )
        create_measurement_mock.assert_called_once()
        measurement_mock.import_data_set_from_measurement_file.assert_called_once_with(
            mock.ANY,
            measuring_instrument=None,
            snapshot_f=None,
            directions=None,
            creator=superuser,
            import_tracks=True,
        )
        self.data_file.close()

    @responses.activate
    def test_call_without_coordinates_and_measuring_site(self):
        user = CustomerUserFactory()
        measurement_mock = mock.Mock(spec=ArgosMeasurement)
        responses.add(
            responses.GET,
            "http://ipinfo.io",
            json={
                "ip": "24.6.61.239",
                "hostname": "c-24-6-61-239.hsd1.ca.comcast.net",
                "city": "Mountain View",
                "region": "California",
                "country": "US",
                "loc": "37.3845,-122.0881",
                "org": "AS7922 Comcast Cable Communications, LLC",
                "postal": "94040",
            },
            status=200,
        )
        with mock.patch.object(
            ArgosMeasurementManager, "create", autospec=True
        ) as create_measurement_mock:
            create_measurement_mock.return_value = measurement_mock
            management.call_command(
                "importargosmeasurementfile",
                "--file",
                self.data_file.name,
                "--creator",
                user.id,
            )
        self.assertEqual(len(responses.calls), 1)
        self.assertEqual(
            create_measurement_mock.call_args.kwargs["coordinates"],
            Point(37.3845, -122.0881, srid=4326),
        )
        measurement_mock.import_data_set_from_measurement_file.assert_called_once()
        self.data_file.close()


class ImportArgosDataCommandTest(TestCase):

    def setUp(self):
        self.data_file = tempfile.NamedTemporaryFile(mode="r")

    def test_simple_call(self):
        snapshot_file = tempfile.NamedTemporaryFile()
        Image.new("RGB", size=(50, 50)).save(snapshot_file, "PNG")
        measuring_instrument = MeasuringInstrumentFactory()
        measurement_mock = mock.Mock(spec=ArgosMeasurement)

        with mock.patch.object(
            ArgosMeasurementManager, "create", autospec=True
        ) as create_measurement_mock:
            create_measurement_mock.return_value = measurement_mock
            management.call_command(
                "importargosdatafile",
                "--file",
                self.data_file.name,
                "--start",
                datetime.datetime(2019, 7, 18).isoformat(),
                # optional
                "--coordinates",
                "50.9201101,7.0980389",
                "--directions",
                "S",
                "E",
                "W",
                "N",
                "SW",
                "--direction-names",
                "S=South",
                "N=North",
                "E=East",
                "W=West",
                "--instrument-serial",
                measuring_instrument.serial,
                "--snapshot",
                snapshot_file.name,
                "--measuring-site-name",
                "Test Site",
                "--download-static-map",
            )

        owner = get_default_distributor()
        create_measurement_mock.assert_called_once_with(
            mock.ANY,  # https://bugs.python.org/issue32092
            measuring_site=None,
            coordinates=Point(50.9201101, 7.0980389, srid=4326),
            creator=None,
            owner=owner,
            direction_names={
                MeasuringObjectMultiDirection.S: "South",
                MeasuringObjectMultiDirection.N: "North",
                MeasuringObjectMultiDirection.E: "East",
                MeasuringObjectMultiDirection.W: "West",
            },
            measuring_site_kwargs={"name": "Test Site", "download_static_map": True},
        )

        measurement_mock.import_data_set_from_data_file.assert_called_once_with(
            mock.ANY,
            measurement_time=datetime.datetime(2019, 7, 18),
            directions=[
                MeasuringObjectMultiDirection.S,
                MeasuringObjectMultiDirection.E,
                MeasuringObjectMultiDirection.W,
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.SW,
            ],
            measuring_instrument=measuring_instrument,
            snapshot_f=mock.ANY,
        )
        self.assertEqual(
            measurement_mock.import_data_set_from_data_file.call_args[1][
                "snapshot_f"
            ].name,
            os.path.basename(snapshot_file.name),
        )
        self.assertEqual(
            measurement_mock.import_data_set_from_data_file.call_args[0][0].name,
            os.path.basename(self.data_file.name),
        )

        self.data_file.close()
        snapshot_file.close()

    def test_measurement_already_exists(self):
        measuring_site = MeasuringSiteFactory()
        measurement_exists_exc = MeasurementUploadAlreadyExistsException(
            upload=mock.MagicMock(),
            f=mock.MagicMock(),
            measuring_instrument=mock.MagicMock(),
            start=mock.MagicMock(),
            measurement_id=0,
        )
        with self.assertRaises(CommandError) as command_exc_ctx:
            with mock.patch.object(
                ArgosMeasurement,
                "import_data_set_from_data_file",
                autospec=True,
                side_effect=measurement_exists_exc,
            ):
                management.call_command(
                    "importargosdatafile",
                    "--file",
                    self.data_file.name,
                    "--measuring-site",
                    measuring_site.id,
                )

        self.assertEqual(str(command_exc_ctx.exception), str(measurement_exists_exc))

    def test_measurement_parser_error(self):
        measuring_site = MeasuringSiteFactory()
        parser_error_exc = ParserError()
        with self.assertRaises(CommandError) as command_exc_ctx:
            with mock.patch.object(
                ArgosMeasurement,
                "import_data_set_from_data_file",
                autospec=True,
                side_effect=parser_error_exc,
            ):
                management.call_command(
                    "importargosdatafile",
                    "--file",
                    self.data_file.name,
                    "--measuring-site",
                    measuring_site.id,
                )

        self.assertEqual(str(command_exc_ctx.exception), str(parser_error_exc))


class GenerateMeasurementCommandTest(TestCase):

    def test_simple_call(self):
        measuring_site = MeasuringSiteFactory()
        snapshot_file = tempfile.NamedTemporaryFile()
        Image.new("RGB", size=(50, 50)).save(snapshot_file, "PNG")
        measuring_instrument = MeasuringInstrumentFactory()
        measurement_mock = mock.Mock(spec=ArgosMeasurement)
        with mock.patch.object(
            ArgosMeasurementManager, "create", autospec=True
        ) as create_measurement_mock:
            create_measurement_mock.return_value = measurement_mock
            management.call_command(
                "generatemeasurement",
                "--measuring-site",
                measuring_site.id,
                "--start",
                "2018-10-10 08:00:00",
                "--end",
                "2018-10-13 18:00:00",
                "--instrument-type",
                "argos",
                # optional
                "--directions",
                "S",
                "E",
                "W",
                "N",
                "--direction-names",
                "S=South",
                "N=North",
                "E=East",
                "W=West",
                "--instrument-serial",
                measuring_instrument.serial,
                "--snapshot",
                snapshot_file.name,
                "--measuring-site-name",
                "Test Site",
                "--download-static-map",
                "--speed-mu",
                "30",
                "--speed-sigma",
                "3",
                "--vehicle-classes",
                "CAR=70",
                "BICYCLE=5",
                "MOTORBIKE=5",
                "TRUCK=5",
                "CAR_W_TRAILER=5",
                "TRANSPORTER_W_WINDOW=3",
                "TRUCK_W_TRAILER=3",
                "BUS=4",
                "--time-frame-start",
                "06:00:00",
                "--time-frame-end",
                "18:00:00",
                "--qualifiers",
                "100=90",
                "75=5",
                "50=5",
            )

        create_measurement_mock.assert_called_once_with(
            mock.ANY,  # https://bugs.python.org/issue32092
            creator=None,
            owner=None,
            measuring_site=measuring_site,
            coordinates=None,
            direction_names={
                MeasuringObjectMultiDirection.S: "South",
                MeasuringObjectMultiDirection.N: "North",
                MeasuringObjectMultiDirection.E: "East",
                MeasuringObjectMultiDirection.W: "West",
            },
            measuring_site_kwargs={"name": "Test Site", "download_static_map": True},
        )

        measurement_mock.create_data_set_from_random_data.assert_called_once_with(
            datetime.datetime(2018, 10, 10, 8, tzinfo=pytz.utc),
            datetime.datetime(2018, 10, 13, 18, tzinfo=pytz.utc),
            directions=[
                MeasuringObjectMultiDirection.S,
                MeasuringObjectMultiDirection.E,
                MeasuringObjectMultiDirection.W,
                MeasuringObjectMultiDirection.N,
            ],
            measuring_instrument=measuring_instrument,
            snapshot_f=mock.ANY,
            speed_mu=30,
            speed_sigma=3,
            vehicle_classes=(
                MeasuringObjectVehicleClass.CAR,
                MeasuringObjectVehicleClass.BICYCLE,
                MeasuringObjectVehicleClass.MOTORBIKE,
                MeasuringObjectVehicleClass.TRUCK,
                MeasuringObjectVehicleClass.CAR_W_TRAILER,
                MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW,
                MeasuringObjectVehicleClass.TRUCK_W_TRAILER,
                MeasuringObjectVehicleClass.BUS,
            ),
            vehicle_class_weights=(70, 5, 5, 5, 5, 3, 3, 4),
            time_frame=(datetime.time(6), datetime.time(18)),
            qualifiers=(100, 75, 50),
            qualifier_weights=(90, 5, 5),
            microseconds=True,
        )
        self.assertEqual(
            measurement_mock.create_data_set_from_random_data.call_args[1][
                "snapshot_f"
            ].name,
            os.path.basename(snapshot_file.name),
        )

        snapshot_file.close()


class GenerateArgosDataFileCommandTest(TestCase):

    def test_simple_call(self):
        data_file = tempfile.NamedTemporaryFile()

        gen_data = [
            (
                datetime.datetime(2018, 10, 10, 8, 1, 25, 334000, tzinfo=pytz.utc),
                "North",
                "West",
                "CAR",
                30,
                100,
            ),
            (
                datetime.datetime(2018, 10, 10, 8, 3, 11, 425000, tzinfo=pytz.utc),
                "West",
                "East",
                "CAR",
                33,
                100,
            ),
        ]

        with mock.patch(
            "measuring.data.random.generate_random_data_file",
            autospec=True,
            return_value=gen_data,
        ) as generate_random_data_file:
            management.call_command(
                "generateargosdatafile",
                "--start",
                "2018-10-10 08:00:00",
                "--end",
                "2018-10-13 18:00:00",
                # optional
                "--distance",
                "10",
                "--amount",
                "2",
                "--directions",
                "North",
                "South",
                "West",
                "East",
                "--speed-mu",
                "30",
                "--speed-sigma",
                "3",
                "--vehicle-classes",
                "CAR=70",
                "BICYCLE=5",
                "MOTORBIKE=5",
                "TRUCK=5",
                "CAR_W_TRAILER=5",
                "TRANSPORTER_W_WINDOW=3",
                "TRUCK_W_TRAILER=3",
                "BUS=4",
                "--time-frame-start",
                "06:00:00",
                "--time-frame-end",
                "18:00:00",
                "--qualifiers",
                "100=90",
                "75=5",
                "50=5",
                "--output-file",
                data_file.name,
            )

        generate_random_data_file.assert_called_once_with(
            mock.ANY,
            datetime.datetime(2018, 10, 10, 8, tzinfo=pytz.utc),
            datetime.datetime(2018, 10, 13, 18, tzinfo=pytz.utc),
            distance=10,
            adt=None,
            amount=2,
            speed_mu=30,
            speed_sigma=3,
            directions=["North", "South", "West", "East"],
            vehicle_classes=(
                "CAR",
                "BICYCLE",
                "MOTORBIKE",
                "TRUCK",
                "CAR_W_TRAILER",
                "TRANSPORTER_W_WINDOW",
                "TRUCK_W_TRAILER",
                "BUS",
            ),
            vehicle_class_weights=(70, 5, 5, 5, 5, 3, 3, 4),
            time_frame=(datetime.time(6), datetime.time(18)),
            qualifiers=(100, 75, 50),
            qualifier_weights=(90, 5, 5),
            microseconds=True,
        )


class MeasurementFileDrawCountingLinesCommandTest(TestCase):

    def _create_snapshot_file(self, snapshot_f):
        img = Image.new("RGB", (10, 10))
        img.save(snapshot_f, "PNG")
        snapshot_f.seek(0)

    def test_simple_call(self):
        file_in = tempfile.NamedTemporaryFile(mode="rb+")
        self._create_snapshot_file(file_in)
        configuration_in = tempfile.NamedTemporaryFile(mode="r")
        file_out = tempfile.NamedTemporaryFile()
        exp_file_out_len = 1346

        with mock.patch(
            "measuring.importing.argos.ArgosXmlConfigurationFileParser.parse",
            return_value=PARSED_CONFIG_UNI_MENSA_1_2_0,
        ):
            management.call_command(
                "measurementfiledrawcountinglines",
                "--file",
                file_in.name,
                "--configuration",
                configuration_in.name,
                "--output-file",
                file_out.name,
            )

        file_out.seek(0)
        self.assertEqual(len(file_out.read()), exp_file_out_len)

        file_in.close()
        configuration_in.close()
        file_out.close()


class MeasurementGenerateArgosConfigFileCommandTest(TestCase):

    def setUp(self):
        self.superuser_distributor_dc = DistributorUserFactory(is_superuser=True)
        self.distributor_dc = self.superuser_distributor_dc.organization
        self.private_key = generate_rsa_private_key()
        self.instrument = MeasuringInstrumentFactory(
            owner=self.distributor_dc,
            serial="123456",
            instrument_type="argos",
            set_up_provision=True,
            set_up_provision__device_public_key__from_private_key=self.private_key,
        )

    def test_simple_call(self):
        with mock.patch("sys.stdout", new_callable=StringIO):
            management.call_command(
                "generateargosconfigfile",
                "--serial",
                self.instrument.serial,
                "--gui-username",
                "test",
                "--gui-password",
                "test",
                "--gui-customer-name",
                "test",
                "--gui-customer-description",
                "test",
            )
            result = sys.stdout.getvalue()
            try:
                content = ArgosConfigFileEncrypt.decrypt_content(
                    result,
                    device_private_key=generate_rsa_private_key_encoded(
                        self.private_key
                    ),
                    server_public_key=self.instrument.server_public_key,
                )
            except ArgosConfigDecryptException as exc:
                self.fail(exc)

            data = json.loads(content)
            self.assertEqual(data["username"], "test")
            self.assertEqual(data["password"], "test")
            self.assertEqual(data["customer_name"], "test")
            self.assertEqual(data["customer_information"], "test")

    def test_simple_call_non_existing_instrument(self):
        with self.assertRaises(CommandError):
            management.call_command(
                "generateargosconfigfile",
                "--serial",
                "non exists",
            )


class ImportArgosMeasurementsCommandTest(TestCase):

    def setUp(self):
        self.data_path = os.path.join(os.path.dirname(__file__), "../importing/tests")

    def test_simple_call(self):
        measuring_site = MeasuringSiteFactory()
        measurement_mock = mock.Mock(spec=ArgosMeasurement)

        with mock.patch.object(
            ArgosMeasurementManager, "create", autospec=True
        ) as create_measurement_mock:
            create_measurement_mock.return_value = measurement_mock
            management.call_command(
                "importargosmeasurementfiles",
                "--path",
                self.data_path,
                "--measuring-site",
                measuring_site.id,
                "--creator",
                measuring_site.creator.id,
            )

        self.assertEqual(create_measurement_mock.call_count, 16)
        self.assertEqual(
            measurement_mock.import_data_set_from_measurement_file.call_count, 16
        )

    def test_invalid_path(self):
        measuring_site = MeasuringSiteFactory()
        measurement_mock = mock.Mock(spec=ArgosMeasurement)

        with self.assertRaisesRegex(CommandError, "not a directory"):
            with mock.patch.object(
                ArgosMeasurementManager, "create", autospec=True
            ) as create_measurement_mock:
                create_measurement_mock.return_value = measurement_mock
                management.call_command(
                    "importargosmeasurementfiles",
                    "--path",
                    "invalid_path",
                    "--measuring-site",
                    measuring_site.id,
                    "--creator",
                    measuring_site.creator.id,
                )


class SuDecryptKeyFromArgos(TestCase):
    def setUp(self):
        self.data_path = os.path.join(os.path.dirname(__file__), "../importing/tests")

        base_url = f"https://api.{settings.DOMAIN}"
        obtain_jwt_token_url = reverse("v1:accounts:token-obtain-pair")
        self.auth_url = f"{base_url}{obtain_jwt_token_url}"
        instrument_detail_url = reverse(
            "v1:measuring:measuring-instrument-detail", kwargs={"serial": "AG000019"}
        )
        self.su_decrypt_key_url = f"{base_url}{instrument_detail_url}su-decrypt-key/"

    @responses.activate
    def test_simple_call(self):
        responses.add(
            responses.POST, self.auth_url, json={"access": "xxxxx"}, status=200
        )
        responses.add(
            responses.POST,
            self.su_decrypt_key_url,
            json={"content": "strong_zip_password"},
            status=200,
            match=[
                responses.matchers.json_params_matcher(
                    {
                        "key": (
                            "MPecbkl5rmQmzkNNCapcNpXXL3x1rGWlm/xRtyYOvEHVU0s/4VoOTM+RGnVJQLAwKqbtQLIVA6KR4xM"
                            "mr1xNJ1guwcohYA0IEqCT1RhL4j7MMjtieGyyi6cXerN2u+oDLUuD9qGe2zo3aZw13hGw0JBEgwd+sKdRRWVNki2r"
                            "DP/IZAvh2jSRon9nRg/fS/wcVH16VlQe4Q83T7ILKGsMO4dwi/Z3InD+BykP/YhyGBaQ8dgXUw/qkrMrLboYSYBQB"
                            "dyRCUWTeBHGpbCU00zvMvmwB07uEUlj0wPEBuUSfc6tl5X3gdhqAlt24nk7QXzlpylTt8bL13dGqwVhfuSxRlBvER"
                            "PqIHkJSRgAMfDS85uPHlsn3IUu3c+HzE4bJksHnt/CQxaQIrSiQjwVT5IwQl5lL5jenc59gVQ7bXBN0oQ2loe6g65L"
                            "rUKI3RhbgBqwlARCx7loqyC6d1jarKIQ5u9hqmkkm205ZYKvuej4wOP3DcWU7DC0m4z/OFtaHkWjAlBO+5JJI62tnX"
                            "W4MrBQHZAolcebhZ01zELYhcrDi8NZJsLGiTRfFetuagdlEiATm9w/E9+XXGpqZ3iAWe7u1uFoBAM+pI7kwo0bTVpl"
                            "+EcPv/vXsUWxGdFgwMbHi48ikpCpI54I1BzhOEkEwO70u0ggyowBg/N4Z/go6e5GobofblG8EBWw"
                        ),
                        "signature": (
                            "UwJlOcrcSdHdu501VSFPhMl1WA8KuPd2gmkoTiMzCu9sg908lvCDhILVPtN9JSC6QT4HbwCG9u"
                            "yTYwfeQQJRQ7Va1QY/vXhu9Bb0YnJDZywLU2RM1N+mpzy1kNYJCdbfqsdSmx+yIjchY1Kwe0Y/NG4E1tY/eJc6iiJA"
                            "L57rBJhGXi6UF1EautCMd75EuOqLb4TCfjj/JDu5yrbCO9eZ4NUuV7jrxqNKbx7S4pAt1qw42pdGyAQCl8wkYKbzea"
                            "E9HOFwiQYjfyaasW2aMK5GUHDFK217nfv6nsw5h+P3Rrc5Yj54MMYJ6tpl3FdThPXFD4fkeZVvTMjsrScGAwhmjg=="
                        ),
                    }
                )
            ],
        )

        out = StringIO()

        with mock.patch(
            "measuring.management.commands.su_decrypt_key_from_argos.getpass",
            return_value="secret",
        ) as getpass_mock:
            management.call_command(
                "su_decrypt_key_from_argos",
                os.path.join(self.data_path, "mauspfad_signed_all_headers.argos"),
                "su@datacollect.com",
                stdout=out,
            )

        self.assertTrue(getpass_mock.called)
        self.assertEqual(2, len(responses.calls))
        self.assertEqual({"content": "strong_zip_password"}, json.loads(out.getvalue()))


class MeasuringAPIClientMixin(APIClientUploadFileMixin):
    """
    API client functionality for measuring app
    """

    get: typing.Callable
    put: typing.Callable
    patch: typing.Callable
    post: typing.Callable
    delete: typing.Callable

    def get_measuring_instruments(self, owner_id=None):
        url = reverse("v1:measuring:measuring-instrument-list")
        params = {}
        if owner_id:
            params["owner"] = owner_id
        return self.get(url, params)

    def create_measuring_instrument_argos_provision(self, serial_lookup, **kwargs):
        url = reverse(
            "v1:measuring:measuring-instrument-argos-provision",
            kwargs={"serial": serial_lookup},
        )
        return self.put(url, data=kwargs, format="json")
