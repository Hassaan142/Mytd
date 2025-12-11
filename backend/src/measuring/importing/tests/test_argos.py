# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import datetime
import io
import os
from io import StringIO
from unittest import mock

import pytz
from django.test import TestCase
from track_counting.track_counting import compute_tracks

from measuring.importing.argos import (
    ARGOS_VEHICLE_CLASSES_NAMES,
    ArgosDataFileParser,
    ArgosDataUtils,
    ArgosDistance,
    ArgosDistanceLine,
    ArgosEnvelope,
    ArgosMeasurementFile,
    ArgosMeasurementFileParser,
    ArgosMissingFileException,
    ArgosPortLine,
    ArgosTrackCountingConfig,
    ArgosTrackingResultProcessor,
    ArgosVehicleClasses,
    ArgosXmlConfigurationFileParser,
)
from measuring.importing.base import ParserError
from measuring.importing.tests.parsed_configs import PARSED_CONFIG_UNI_MENSA_1_2_0
from measuring.importing.tests.port_lines import (
    PORT_LINES_EKZ_WEIDEN,
    PORT_LINES_MAUSPFAD,
)
from measuring.importing.tests.utils import build_tracks_from_counting_data
from utils.encryption import (
    generate_rsa_private_key_encoded,
    generate_rsa_public_key_encoded,
)


class ArgosDataUtilsTests(TestCase):
    @staticmethod
    def _data_yielder():
        sample_raw_data = [
            (
                "1970-01-01 00:00:09.779+0000",
                "A",
                "1970-01-01 00:00:12.881+0000",
                "B",
                "car",
                100,
                None,
            ),
            (
                "1970-01-01 00:00:10.159+0000",
                "A",
                "1970-01-01 00:00:13.408+0000",
                "C",
                "car",
                100,
                None,
            ),
            (
                "1970-01-01 00:00:11.598+0000",
                "C",
                "1970-01-01 00:00:14.539+0000",
                "A",
                "truck",
                100,
                None,
            ),
            (
                "1970-01-01 00:00:13.975+0000",
                "C",
                "1970-01-01 00:00:16.077+0000",
                "B",
                "car",
                100,
                None,
            ),
            (
                "1970-01-01 00:00:15.118+0000",
                "A",
                "1970-01-01 00:00:17.666+0000",
                "B",
                "car",
                100,
                None,
            ),
            (
                "1970-01-01 00:00:16.632+0000",
                "B",
                "1970-01-01 00:00:18.275+0000",
                "A",
                "car",
                100,
                None,
            ),
            (
                "1970-01-01 00:00:17.185+0000",
                "B",
                "1970-01-01 00:00:19.831+0000",
                "C",
                "car",
                100,
                None,
            ),
        ]
        for row in sample_raw_data:
            yield row

    def test_prepare_data(self):
        measured_data = ArgosDataUtils.prepare_data(
            data=self._data_yielder(),
            start=datetime.datetime(2018, 9, 27, 14, 10, tzinfo=pytz.utc),
        )

        self.assertEqual(
            list(measured_data),
            [
                {
                    "origin_ts": datetime.datetime(
                        2018, 9, 27, 14, 10, 9, 779000, tzinfo=pytz.utc
                    ),
                    "destination_ts": datetime.datetime(
                        2018, 9, 27, 14, 10, 12, 881000, tzinfo=pytz.utc
                    ),
                    "origin": "A",
                    "destination": "B",
                    "vehicle_class": ArgosVehicleClasses.CAR,
                    "qualifier": 1.0,
                    "stations": None,
                },
                {
                    "origin_ts": datetime.datetime(
                        2018, 9, 27, 14, 10, 10, 159000, tzinfo=pytz.utc
                    ),
                    "destination_ts": datetime.datetime(
                        2018, 9, 27, 14, 10, 13, 408000, tzinfo=pytz.utc
                    ),
                    "origin": "A",
                    "destination": "C",
                    "vehicle_class": ArgosVehicleClasses.CAR,
                    "qualifier": 1.0,
                    "stations": None,
                },
                {
                    "origin_ts": datetime.datetime(
                        2018, 9, 27, 14, 10, 11, 598000, tzinfo=pytz.utc
                    ),
                    "destination_ts": datetime.datetime(
                        2018, 9, 27, 14, 10, 14, 539000, tzinfo=pytz.utc
                    ),
                    "origin": "C",
                    "destination": "A",
                    "vehicle_class": ArgosVehicleClasses.TRUCK,
                    "qualifier": 1.0,
                    "stations": None,
                },
                {
                    "origin_ts": datetime.datetime(
                        2018, 9, 27, 14, 10, 13, 975000, tzinfo=pytz.utc
                    ),
                    "destination_ts": datetime.datetime(
                        2018, 9, 27, 14, 10, 16, 77000, tzinfo=pytz.utc
                    ),
                    "origin": "C",
                    "destination": "B",
                    "vehicle_class": ArgosVehicleClasses.CAR,
                    "qualifier": 1.0,
                    "stations": None,
                },
                {
                    "origin_ts": datetime.datetime(
                        2018, 9, 27, 14, 10, 15, 118000, tzinfo=pytz.utc
                    ),
                    "destination_ts": datetime.datetime(
                        2018, 9, 27, 14, 10, 17, 666000, tzinfo=pytz.utc
                    ),
                    "origin": "A",
                    "destination": "B",
                    "vehicle_class": ArgosVehicleClasses.CAR,
                    "qualifier": 1.0,
                    "stations": None,
                },
                {
                    "origin_ts": datetime.datetime(
                        2018, 9, 27, 14, 10, 16, 632000, tzinfo=pytz.utc
                    ),
                    "destination_ts": datetime.datetime(
                        2018, 9, 27, 14, 10, 18, 275000, tzinfo=pytz.utc
                    ),
                    "origin": "B",
                    "destination": "A",
                    "vehicle_class": ArgosVehicleClasses.CAR,
                    "qualifier": 1.0,
                    "stations": None,
                },
                {
                    "origin_ts": datetime.datetime(
                        2018, 9, 27, 14, 10, 17, 185000, tzinfo=pytz.utc
                    ),
                    "destination_ts": datetime.datetime(
                        2018, 9, 27, 14, 10, 19, 831000, tzinfo=pytz.utc
                    ),
                    "origin": "B",
                    "destination": "C",
                    "vehicle_class": ArgosVehicleClasses.CAR,
                    "qualifier": 1.0,
                    "stations": None,
                },
            ],
        )


class ArgosDataFileParserTests(TestCase):
    def test_argos_data_file_parse(self):
        """
        Test ARGOS data file parsing
        """
        start = datetime.datetime(2018, 9, 27, 14, 10, tzinfo=pytz.utc)
        data_file = StringIO(
            "1970-01-01 00:01:23.234+00:00,Charlie,1970-01-01"
            " 00:01:25.865+00:00,Bravo,car,100,,0,\n1970-01-01"
            " 00:01:24.543+00:00,Delta,1970-01-01"
            " 00:01:26.934+00:00,Alpha,car,100,,0,\n1970-01-03"
            " 00:01:24.000+00:00,Delta,1970-01-03"
            " 00:01:26.000+00:00,Alpha,car,100,,0,\n"
        )

        data = ArgosDataFileParser.parse(
            data_file,
            start=start,
        )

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

        self.assertEqual(list(data), exp_data)

    def test_argos_data_file_parse_file_including_spaces_in_direction_names(self):
        """
        Atm direction names are not quoted in the track_count_info.txt.
        The parser currently checks delimiter for space and comma and thus fails
        in that case.
        It needs to assume comma is used in that case.
        However, the track count info module needs to be fixed to add quotation marks.
        """
        start = datetime.datetime(2018, 9, 27, 14, 10, tzinfo=pytz.utc)
        data_file = StringIO(
            "1970-01-01 00:00:01.172+0000,Blvd Gob N. Debrot - richting"
            " Playa,1970-01-01 00:00:02.608+0000,Blvd Gob. N. Debrot - richting"
            " hato,car,1.0,5\n1970-01-01 00:00:05.795+0000,Blvd Gob N. Debrot -"
            " richting Playa,1970-01-01 00:00:07.298+0000,Blvd Gob. N. Debrot -"
            " richting hato,car,1.0,8\n1970-01-01 00:00:14.841+0000,Blvd Gob. N. Debrot"
            " - richting hato,1970-01-01 00:00:16.421+0000,Blvd Gob N. Debrot -"
            " richting Playa,car,1.0,9\n1970-01-01 00:00:17.600+0000,Blvd Gob. N."
            " Debrot - richting hato,1970-01-01 00:00:19.420+0000,Blvd Gob N. Debrot -"
            " richting Playa,car,1.0,11\n1970-01-01 00:00:20.204+0000,Blvd Gob. N."
            " Debrot - richting hato,1970-01-01 00:00:22.026+0000,Blvd Gob N. Debrot -"
            " richting Playa,car,1.0,13\n1970-01-01 00:00:24.764+0000,Blvd Gob N."
            " Debrot - richting Playa,1970-01-01 00:00:26.459+0000,Blvd Gob. N. Debrot"
            " - richting hato,car,1.0,15\n1970-01-01 00:00:34.398+0000,Blvd Gob. N."
            " Debrot - richting hato,1970-01-01 00:00:36.107+0000,Blvd Gob N. Debrot -"
            " richting Playa,car,0.951,23\n1970-01-01 00:00:36.563+0000,Blvd Gob. N."
            " Debrot - richting hato,1970-01-01 00:00:38.126+0000,Blvd Gob N. Debrot -"
            " richting Playa,car,1.0,24\n1970-01-01 00:00:56.838+0000,Kaya"
            " Neerlandia,1970-01-01 00:00:58.530+0000,Blvd Gob. N. Debrot - richting"
            " hato,car,1.0,28\n1970-01-01 00:00:45.698+0000,Blvd Gob. N. Debrot -"
            " richting hato,1970-01-01 00:00:47.775+0000,Blvd Gob N. Debrot - richting"
            " Playa,car,1.0,30\n"
        )

        data = ArgosDataFileParser.parse(
            data_file,
            start=start,
        )

        self.assertEqual(10, len(list(data)))


class ArgosCountingTests(TestCase):
    def test_count_tracks(self):
        port_lines = [ArgosPortLine(**pl) for pl in PORT_LINES_MAUSPFAD]
        class_labels_f = io.StringIO("\n".join(ARGOS_VEHICLE_CLASSES_NAMES))
        f_tracking_results_path = os.path.join(
            os.path.dirname(__file__), "motresults.csv"
        )

        with open(f_tracking_results_path, "rb") as f_tracking_results:
            with mock.patch("random.randrange", return_value=50):
                results = compute_tracks(
                    mot_file=f_tracking_results,
                    class_labels_file=class_labels_f,
                    config=ArgosTrackCountingConfig(lines=port_lines, distances=[]),
                    track_joining=True,
                    partner_guessing=True,
                    magnetic_port_lines=True,
                )

            track_count_result = "\n".join(
                [
                    str(passage.get_count_info())
                    for result in results
                    for passage in result.passages
                ]
            )
            self.assertEqual(
                "1970-01-01 00:00:32.088000+0000,D,1970-01-01"
                " 00:00:33.828000+0000,A,car,0.894,,0\n1970-01-01"
                " 00:00:28.885000+0000,D,1970-01-01"
                " 00:00:35.089000+0000,C,car,0.876,,0\n1970-01-01"
                " 00:00:34.687000+0000,D,1970-01-01"
                " 00:00:36.686000+0000,A,car,0.783,,0\n1970-01-01"
                " 00:00:36.429000+0000,D,1970-01-01"
                " 00:00:38.686000+0000,A,car,0.82,,0\n1970-01-01"
                " 00:00:38.348000+0000,D,1970-01-01"
                " 00:00:39.820000+0000,A,car,0.756,,0\n1970-01-01"
                " 00:00:38.160000+0000,D,1970-01-01"
                " 00:00:40.479000+0000,A,car,0.854,,0\n1970-01-01"
                " 00:00:42.081000+0000,D,1970-01-01"
                " 00:00:43.690000+0000,A,car,0.948,,0\n1970-01-01"
                " 00:00:43.751000+0000,D,1970-01-01"
                " 00:00:45.759000+0000,A,transporter-cargo,0.813,,0\n1970-01-01"
                " 00:00:44.886000+0000,D,1970-01-01"
                " 00:00:46.680000+0000,A,transporter-cargo,0.837,,0\n1970-01-01"
                " 00:00:45.946000+0000,D,1970-01-01"
                " 00:00:47.686000+0000,A,car,0.84,,0\n1970-01-01"
                " 00:00:47.418000+0000,C,1970-01-01"
                " 00:00:50.951000+0000,D,car,0.829,,0\n1970-01-01"
                " 00:00:48.684000+0000,B,1970-01-01"
                " 00:00:52.484000+0000,C,car,0.844,,0\n1970-01-01"
                " 00:00:53.749000+0000,B,1970-01-01"
                " 00:00:59.160000+0000,A,car,0.894,,0\n1970-01-01"
                " 00:00:51.571000+0000,B,1970-01-01"
                " 00:01:00.681000+0000,C,car,0.93,,0\n1970-01-01"
                " 00:00:54.280000+0000,B,1970-01-01"
                " 00:00:57.418000+0000,C,car,0.86,,0\n1970-01-01"
                " 00:00:59.160000+0000,B,1970-01-01"
                " 00:01:01.817000+0000,C,car,0.764,,0",
                track_count_result,
            )


class ArgosTrackingResultProcessorTests(TestCase):
    def test_count_tracks(self):
        counting_config = ArgosTrackCountingConfig(
            [ArgosPortLine(**pl) for pl in PORT_LINES_MAUSPFAD]
        )
        f_tracking_results_path = os.path.join(
            os.path.dirname(__file__), "motresults.csv"
        )

        with open(f_tracking_results_path, "rb") as f_tracking_results:
            with mock.patch("random.randrange", return_value=50):
                valid_tracks = ArgosTrackingResultProcessor.count_tracks(
                    f_tracking_results=f_tracking_results,
                    counting_config=counting_config,
                )

            track_rows = "\n".join(
                [str(track.get_count_info()) for track in valid_tracks]
            )
            self.assertEqual(
                "\n".join(
                    [
                        '1970-01-01 00:00:32.088000+0000,"D",1970-01-01'
                        ' 00:00:33.828000+0000,"A",car,0.894,,0\n1970-01-01'
                        ' 00:00:28.885000+0000,"D",1970-01-01'
                        ' 00:00:35.089000+0000,"C",car,0.876,,0\n1970-01-01'
                        ' 00:00:34.687000+0000,"D",1970-01-01'
                        ' 00:00:36.686000+0000,"A",car,0.783,,0\n1970-01-01'
                        ' 00:00:36.429000+0000,"D",1970-01-01'
                        ' 00:00:38.686000+0000,"A",car,0.82,,0\n1970-01-01'
                        ' 00:00:38.348000+0000,"D",1970-01-01'
                        ' 00:00:39.820000+0000,"A",car,0.756,,0\n1970-01-01'
                        ' 00:00:38.160000+0000,"D",1970-01-01'
                        ' 00:00:40.479000+0000,"A",car,0.854,,0\n1970-01-01'
                        ' 00:00:42.081000+0000,"D",1970-01-01'
                        ' 00:00:43.690000+0000,"A",car,0.948,,0\n1970-01-01'
                        ' 00:00:43.751000+0000,"D",1970-01-01'
                        ' 00:00:45.759000+0000,"A",transporter-cargo,0.813,,0\n'
                        '1970-01-01 00:00:44.886000+0000,"D",1970-01-01'
                        ' 00:00:46.680000+0000,"A",transporter-cargo,0.837,,0\n'
                        '1970-01-01 00:00:45.946000+0000,"D",1970-01-01'
                        ' 00:00:47.686000+0000,"A",car,0.84,,0\n1970-01-01'
                        ' 00:00:47.418000+0000,"C",1970-01-01'
                        ' 00:00:50.951000+0000,"D",car,0.829,,0\n1970-01-01'
                        ' 00:00:48.684000+0000,"B",1970-01-01'
                        ' 00:00:52.484000+0000,"C",car,0.844,,0\n1970-01-01'
                        ' 00:00:53.749000+0000,"B",1970-01-01'
                        ' 00:00:59.160000+0000,"A",car,0.894,,0\n1970-01-01'
                        ' 00:00:51.571000+0000,"B",1970-01-01'
                        ' 00:01:00.681000+0000,"C",car,0.93,,0\n1970-01-01'
                        ' 00:00:54.280000+0000,"B",1970-01-01'
                        ' 00:00:57.418000+0000,"C",car,0.86,,0\n1970-01-01'
                        ' 00:00:59.160000+0000,"B",1970-01-01'
                        ' 00:01:01.817000+0000,"C",car,0.764,,0'
                    ]
                ),
                track_rows,
            )

    def test_count_tracks_release_1_2_0(self):
        f_tracking_results_path = os.path.join(
            os.path.dirname(__file__), "motresults_1_2_0.csv"
        )

        with open(f_tracking_results_path, "rb") as f_tracking_results:
            with mock.patch("random.randrange", return_value=50):
                valid_tracks = ArgosTrackingResultProcessor.count_tracks(
                    f_tracking_results=f_tracking_results,
                    counting_config=PARSED_CONFIG_UNI_MENSA_1_2_0,
                )

            track_rows = "\n".join(
                [str(track.get_count_info()) for track in valid_tracks]
            )
            self.assertEqual(
                '1970-01-01 00:00:08.700950+00:00,"D",1970-01-01'
                ' 00:00:09.903091+00:00,"B",train,0.721,,0\n1970-01-01'
                ' 00:00:10.490498+00:00,"D",1970-01-01'
                ' 00:00:13.582494+00:00,"B",car,0.119,,0\n1970-01-01'
                ' 00:00:18.203346+00:00,"B",1970-01-01'
                ' 00:00:22.700053+00:00,"D",bicycle,0.742,,0\n1970-01-01'
                ' 00:00:17.877425+00:00,"B",1970-01-01'
                ' 00:00:23.286414+00:00,"D",bicycle,0.543,,0\n1970-01-01'
                ' 00:00:26.052335+00:00,"D",1970-01-01'
                ' 00:00:27.987060+00:00,"B",bicycle,0.787,,0\n1970-01-01'
                ' 00:00:30.936442+00:00,"A",1970-01-01'
                ' 00:00:32.079659+00:00,"B",bicycle,0.948,,0\n1970-01-01'
                ' 00:00:36.115441+00:00,"D",1970-01-01'
                ' 00:00:38.279034+00:00,"A",bicycle,0.772,,0\n1970-01-01'
                ' 00:00:40.988532+0000,"D",1970-01-01'
                ' 00:00:44.833699+0000,"A",bicycle,0.091,,0\n1970-01-01'
                ' 00:00:42.385317+0000,"A",1970-01-01'
                ' 00:00:46.427983+0000,"D",bicycle,0.22,,0\n1970-01-01'
                ' 00:00:42.317050+00:00,"D",1970-01-01'
                ' 00:00:44.313457+00:00,"B",bicycle,0.735,,0\n1970-01-01'
                ' 00:00:55.270075+00:00,"B",1970-01-01'
                ' 00:00:56.169560+00:00,"D",motorbike,0.759,,0\n1970-01-01'
                ' 00:00:58.775607+00:00,"D",1970-01-01'
                ' 00:01:03.918074+00:00,"A",bicycle,0.479,,0\n1970-01-01'
                ' 00:01:02.936237+00:00,"B",1970-01-01'
                ' 00:01:03.428381+00:00,"A",bicycle,0.953,,0\n1970-01-01'
                ' 00:01:03.109384+00:00,"B",1970-01-01'
                ' 00:01:03.717994+00:00,"A",bicycle,0.857,,0\n1970-01-01'
                ' 00:00:54.694798+0000,"P3",1970-01-01'
                ' 00:01:06.761391+0000,"P2",pedestrian,0.468,,0\n1970-01-01'
                ' 00:00:56.463427+00:00,"D",1970-01-01'
                ' 00:01:05.829482+00:00,"B",bicycle,0.648,,0\n1970-01-01'
                ' 00:01:03.666723+00:00,"B",1970-01-01'
                ' 00:01:04.859052+00:00,"D",car,0.993,,0\n1970-01-01'
                ' 00:00:00.139806+0000,"B",1970-01-01'
                ' 00:00:04.780352+00:00,"D",bicycle,0.899,,0\n1970-01-01'
                ' 00:00:56.428030+0000,"P1",1970-01-01'
                ' 00:01:06.761391+0000,"P2",pedestrian,0.657,,0\n1970-01-01'
                ' 00:01:01.695030+0000,"P2",1970-01-01'
                ' 00:01:06.761391+0000,"P1",pedestrian,0.815,,0\n1970-01-01'
                ' 00:01:03.362834+0000,"P2",1970-01-01'
                ' 00:01:06.761391+0000,"P1",pedestrian,0.511,,0',
                track_rows,
            )


class ArgosXmlConfigurationFileParserTests(TestCase):
    def setUp(self) -> None:
        self.f_config_path = os.path.join(
            os.path.dirname(__file__), "argos_configuration.xml"
        )
        self.f_config_path_w_distance = os.path.join(
            os.path.dirname(__file__), "argos_configuration_with_distance.xml"
        )
        self.f_config_path_w_distance = os.path.join(
            os.path.dirname(__file__), "argos_configuration_with_pitch_angle.xml"
        )
        self.f_config_path_release_1_2_0 = os.path.join(
            os.path.dirname(__file__), "argos_configuration_1_2_0.xml"
        )

    def test_parse_configuration_file(self):
        """
        Test parsing configuration file
        """
        with open(self.f_config_path, "rb") as f_config:
            counting_config = ArgosXmlConfigurationFileParser.parse(
                f_config, "config.xml"
            )

        self.assertEqual(
            counting_config,
            ArgosTrackCountingConfig(
                [ArgosPortLine(**pl) for pl in PORT_LINES_EKZ_WEIDEN]
            ),
        )

    def test_parse_configuration_file_distances(self):
        with open(self.f_config_path_w_distance, "rb") as f_config:
            counting_config = ArgosXmlConfigurationFileParser.parse(
                f_config, "config.xml"
            )

        self.assertEqual(
            counting_config.speed_distances,
            [
                ArgosDistance(
                    line=ArgosDistanceLine(
                        x1=0.3412875599311935,
                        y1=0.5228013029315961,
                        x2=0.48768436848076707,
                        y2=0.741042345276873,
                    ),
                    distance=600,
                    from_port_line="A",
                    to_port_line="B",
                )
            ],
        )

    def test_parse_configuration_file_with_pitch_angle(self):
        with open(self.f_config_path_w_distance, "rb") as f_config:
            counting_config = ArgosXmlConfigurationFileParser.parse(
                f_config, "config.xml"
            )
            self.assertEqual(counting_config.pitch_angle, 23.0)

    def test_parse_configuration_file_release_1_2_0(self):
        with open(self.f_config_path_release_1_2_0, "rb") as f_config:
            counting_config = ArgosXmlConfigurationFileParser.parse(
                f_config, "config.xml"
            )
            self.assertEqual(
                PARSED_CONFIG_UNI_MENSA_1_2_0,
                counting_config,
            )


class ArgosMeasurementFileParserTests(TestCase):
    def test_parse_envelope(self):
        measurement_file_path = os.path.join(
            os.path.dirname(__file__), "mauspfad.argos"
        )
        with open(measurement_file_path, "rb") as f:
            measurement_file_obj = ArgosMeasurementFileParser.parse_envelope(
                f, allow_missing_signature=True
            )
            self.assertEqual(
                measurement_file_obj.file_obj.read(4).hex(), "504b0304"
            )  # zip file magic number

        self.assertEqual(
            measurement_file_obj.envelope.time,
            datetime.datetime(2020, 5, 13, 19, 40, tzinfo=pytz.UTC),
        )
        self.assertEqual(measurement_file_obj.envelope.serial, "42")
        self.assertEqual(measurement_file_obj.envelope.location, "mauspfad")
        self.assertEqual(measurement_file_obj.envelope.key, "strong_zip_password")
        self.assertEqual(measurement_file_obj.envelope.signature, None)

    def test_parse_envelope_with_signature(self):
        measurement_file_path = os.path.join(
            os.path.dirname(__file__), "mauspfad_signed.argos"
        )
        with open(measurement_file_path, "rb") as f:
            measurement_file_obj = ArgosMeasurementFileParser.parse_envelope(
                f, allow_missing_signature=False
            )

        signature = (
            "ABUB6Gvt7a1oDkEZwbPmIblW5NHArzxPyUIB0MyTMt/d8+xq8kJ4kAWEHVZmCKQi4DXktq1B2hrLWPwo"
            "6a9SPYSkIDsJ1uGnptmamfkvO2TxFb+HLbLeOFUhwx8DiAbSv4hLt6BQ/oW9CZiRFmC7/d9cYn1TGJbd"
            "HU8j2dI6hR46k+tVl+CjRy+fG7iOL62ObpxyoU28f3UhaV88jgvbD5CaeldshExMiRQqGoi8v0LSb498"
            "50pnP9eDLcTyygqmcyuAIPZ7v2z8CvZ623Mu++9+m2ObkKK120qt3vKBFmeD5ZgbMmeHCB57oVkzqfFm"
            "1FlTbitsS8dtmVRZDujXaw=="
        )

        self.assertEqual(measurement_file_obj.envelope.signature, signature)

    def test_parse_envelope_raises_if_file_is_empty(self):
        f = io.BytesIO(b"")
        with self.assertRaises(ParserError):
            ArgosMeasurementFileParser.parse_envelope(f, allow_missing_signature=False)

    def test_parse_envelope_raises_if_file_is_not_valid(self):
        f = io.BytesIO(b"\x00\x00\x00\x00")
        with self.assertRaises(ParserError):
            ArgosMeasurementFileParser.parse_envelope(f, allow_missing_signature=False)


class ArgosEnvelopeTests(TestCase):
    def test_to_file_str(self):
        envelope = ArgosEnvelope(
            time=datetime.datetime(2020, 6, 19, 12, 0, 3, 123998, tzinfo=pytz.UTC),
            location="test",
            serial="AG000001",
            key="test",
            signature="test",
        )
        self.assertEqual(
            envelope.to_file_str(),
            "serial: AG000001\n"
            "key: test\n"
            "signature: test\n"
            "time: 2020-06-19 12:00:03.123998+00:00\n"
            "location: test\n"
            "ui_version: None\n"
            "detector_version: None\n"
            "tracking_version: None\n"
            "counting_version: None\n",
        )


class ArgosMeasurementFileTests(TestCase):
    def setUp(self):
        self._measurement_file_path = os.path.join(
            os.path.dirname(__file__), "mauspfad.argos"
        )
        self._measurement_file_path_wo_track_count_info = os.path.join(
            os.path.dirname(__file__), "mauspfad_wo_track_count_info.argos"
        )
        self._measurement_file_path_signed = os.path.join(
            os.path.dirname(__file__), "mauspfad_signed.argos"
        )

    def _read_encryption_device_public_key(self):
        device_public_key_path = os.path.join(
            os.path.dirname(__file__), "mauspfad_device.pub"
        )
        with open(device_public_key_path, "r") as f:
            return f.read()

    def _read_encryption_second_device_public_key(self):
        device_public_key_path = os.path.join(
            os.path.dirname(__file__), "mauspfad_device2.pub"
        )
        with open(device_public_key_path, "r") as f:
            return f.read()

    def _read_encryption_server_private_key(self):
        server_private_key_path = os.path.join(
            os.path.dirname(__file__), "mauspfad_server.key"
        )
        with open(server_private_key_path, "r") as f:
            return f.read()

    def _test_extract_GENERIC_file(
        self, func_name_suffix, file_len, measurement_file_path=None
    ):
        """
        Test extracting snapshot image from ARGOS measurement file
        """
        if measurement_file_path is None:
            measurement_file_path = self._measurement_file_path
        with open(measurement_file_path, "rb") as f:
            with ArgosMeasurementFileParser.parse_envelope(
                f, allow_missing_signature=True
            ) as measurement_file_obj:
                fp, _ = getattr(
                    measurement_file_obj, "extract_{}".format(func_name_suffix)
                )()
            self.assertEqual(len(fp.read()), file_len)

    def _get_counting_conf(self):
        return ArgosTrackCountingConfig(
            [ArgosPortLine(**pl) for pl in PORT_LINES_EKZ_WEIDEN]
        )

    def test_create(self):
        exp_envelope = ArgosEnvelope(
            time=datetime.datetime(2020, 6, 19, 12, 0, 3, 123998, tzinfo=pytz.UTC),
            end_time=None,
            location="test",
            serial="AG000001",
            ui_version="v0.0.149",
            detector_version="release-0.27",
            tracking_version="v7.6",
            counting_version="v7.12",
            key="test",
        )
        exp_snapshot_f = io.BytesIO(b"snapshot")
        exp_configuration_f = io.BytesIO(b"configuration")
        exp_tracking_results_f = io.BytesIO(b"tracking_results")
        exp_counting_results_f = io.BytesIO(b"counting_results")
        f = ArgosMeasurementFile.create(
            envelope=exp_envelope,
            snapshot_f=exp_snapshot_f,
            configuration_f=exp_configuration_f,
            tracking_results_f=exp_tracking_results_f,
            counting_results_f=exp_counting_results_f,
        ).file_obj

        measurement_file_obj = ArgosMeasurementFileParser.parse_envelope(
            f, allow_missing_signature=True
        )
        self.assertEqual(measurement_file_obj.envelope, exp_envelope)

        self.assertEqual(measurement_file_obj.verify("", ""), True)

        snapshot_f, _ = measurement_file_obj.extract_snapshot_file()
        self.assertEqual(snapshot_f.read(), exp_snapshot_f.getvalue())

        configuration_f, _ = measurement_file_obj.extract_configuration_file()
        self.assertEqual(configuration_f.read(), exp_configuration_f.getvalue())

        tracking_results_f, _ = measurement_file_obj.extract_tracking_results_file()
        self.assertEqual(tracking_results_f.read(), exp_tracking_results_f.getvalue())

        counting_results_f, _ = measurement_file_obj.extract_data_file()
        self.assertEqual(counting_results_f.read(), exp_counting_results_f.getvalue())

        snapshot_f.close()
        configuration_f.close()
        tracking_results_f.close()
        counting_results_f.close()

    def test_extract_snapshot_file(self):
        """
        Test extracting snapshot image from ARGOS measurement file
        """
        self._test_extract_GENERIC_file("snapshot_file", 223437)

    def test_extract_tracking_results_file(self):
        """
        Test motresults CSV file from ARGOS measurement file
        """
        self._test_extract_GENERIC_file("tracking_results_file", 618041)

    def test_extract_configuration_file(self):
        """
        Test configuration XML file from ARGOS measurement file
        """
        self._test_extract_GENERIC_file("configuration_file", 2806)

    def test_extract_data_file(self):
        """
        Test data TXT file from ARGOS measurement file
        """
        self._test_extract_GENERIC_file("data_file", 2889)

    def test_extract_missing_file(self):
        """
        Test file is missing from ARGOS measurement file archive
        """
        with self.assertRaises(ArgosMissingFileException):
            self._test_extract_GENERIC_file(
                "data_file",
                31440,
                measurement_file_path=self._measurement_file_path_wo_track_count_info,
            )

    def test_parse_configuration(self):
        """
        Test parsing ARGOS measurement file configuration.
        """
        _CONFIG_FILE_SIZE_LEN = 2806
        counting_conf = self._get_counting_conf()
        with open(self._measurement_file_path, "rb") as f:
            with ArgosMeasurementFileParser.parse_envelope(
                f, allow_missing_signature=True
            ) as measurement_file_obj:

                def config_file_parse(config_f, file_name):
                    self.assertEqual(len(config_f.read()), _CONFIG_FILE_SIZE_LEN)
                    self.assertEqual(file_name, "configuration.xml")
                    return counting_conf

                result = measurement_file_obj.parse_configuration(
                    config_file_parse=config_file_parse
                )

        self.assertEqual(result, counting_conf)

    def test_parse_data(self):
        """
        Test parsing ARGOS measurement file data.
        """
        _DATA_FILE_SIZE_LEN = 2853
        exp_measured_data = [
            {
                "timestamp": datetime.datetime(
                    2018, 9, 27, 14, 11, 23, 234000, tzinfo=pytz.utc
                ),
                "origin": "A",
                "destination": "B",
                "vehicle_class": ArgosVehicleClasses.CAR,
                "qualifier": 100,
            }
        ]

        def data_file_parse(f_data, start):
            self.assertEqual(len(f_data.read()), _DATA_FILE_SIZE_LEN)
            self.assertEqual(
                start, datetime.datetime(2020, 5, 13, 19, 40, tzinfo=pytz.UTC)
            )
            return exp_measured_data

        with open(self._measurement_file_path, "rb") as f:
            with ArgosMeasurementFileParser.parse_envelope(
                f, allow_missing_signature=True
            ) as measurement_file_obj:
                measured_data = list(
                    measurement_file_obj.parse_data(data_file_parse=data_file_parse)
                )

        self.assertEqual(measured_data, exp_measured_data)

    def test_count_tracks_from_mot_file(self):
        _TRACKING_RESULTS_FILE_SIZE_LEN = 618041
        exp_counting_conf = self._get_counting_conf()
        counting_results_f = io.StringIO()
        mocked_counting_data = [
            ("00:00:10.134", "E", "00:00:13.350", "B", "car", "22.796", "", "0"),
            ("00:00:09.779", "B", "00:00:12.856", "E", "car", "20.8302", "", "0"),
        ]
        with open(self._measurement_file_path, "rb") as f:
            with ArgosMeasurementFileParser.parse_envelope(
                f, allow_missing_signature=True
            ) as measurement_file_obj:

                def count_tracks(
                    f_tracking_results, counting_config, *_args, **_kwargs
                ):
                    self.assertEqual(
                        len(f_tracking_results.read()), _TRACKING_RESULTS_FILE_SIZE_LEN
                    )
                    self.assertEqual(exp_counting_conf, counting_config)
                    for track in build_tracks_from_counting_data(mocked_counting_data):
                        yield track

                measurement_file_obj.count_tracks_from_mot_file(
                    counting_results_file=counting_results_f,
                    counting_config=exp_counting_conf,
                    count_tracks=count_tracks,
                )

        self.assertEqual(
            counting_results_f.getvalue(),
            "\n".join([",".join(row) for row in mocked_counting_data]),
        )

    def test_verify(self):
        with open(self._measurement_file_path_signed, "rb") as f:
            measurement_file_obj = ArgosMeasurementFileParser.parse_envelope(f)

        device_public_key = self._read_encryption_device_public_key()
        server_private_key = self._read_encryption_server_private_key()

        self.assertTrue(
            measurement_file_obj.verify(
                device_public_key=device_public_key,
                server_private_key=server_private_key,
            )
        )

        measurement_file_obj.close()

    def test_verify_allow_missing_signature(self):
        measurement_file_path = os.path.join(
            os.path.dirname(__file__), "mauspfad.argos"
        )
        with open(measurement_file_path, "rb") as f:
            measurement_file_obj = ArgosMeasurementFileParser.parse_envelope(
                f, allow_missing_signature=True
            )

        device_public_key = generate_rsa_public_key_encoded()
        server_private_key = generate_rsa_private_key_encoded()

        self.assertTrue(
            measurement_file_obj.verify(
                device_public_key=device_public_key,
                server_private_key=server_private_key,
            )
        )

        measurement_file_obj.close()

    def test_verify_mismatch_header(self):
        measurement_file_path = os.path.join(
            os.path.dirname(__file__), "mauspfad_mod_header.argos"
        )
        with open(measurement_file_path, "rb") as f:
            measurement_file_obj = ArgosMeasurementFileParser.parse_envelope(f)

        device_public_key = self._read_encryption_second_device_public_key()
        server_private_key = self._read_encryption_server_private_key()

        with self.assertRaises(ParserError) as context:
            measurement_file_obj.verify(
                device_public_key=device_public_key,
                server_private_key=server_private_key,
            )
        self.assertEqual("Header ui_version mismatch", str(context.exception))

    def test_verify_signed_all_headers(self):
        measurement_file_path = os.path.join(
            os.path.dirname(__file__), "mauspfad_signed_all_headers.argos"
        )
        with open(measurement_file_path, "rb") as f:
            measurement_file_obj = ArgosMeasurementFileParser.parse_envelope(f)

        device_public_key = self._read_encryption_second_device_public_key()
        server_private_key = self._read_encryption_server_private_key()

        self.assertTrue(
            measurement_file_obj.verify(
                device_public_key=device_public_key,
                server_private_key=server_private_key,
            )
        )

    def test_extract_file_if_encrypted(self):
        _CONFIG_FILE_SIZE_LEN = 2806
        device_public_key = self._read_encryption_device_public_key()
        server_private_key = self._read_encryption_server_private_key()

        with open(self._measurement_file_path_signed, "rb") as f:
            with ArgosMeasurementFileParser.parse_envelope(f) as measurement_file_obj:
                measurement_file_obj.verify(
                    device_public_key=device_public_key,
                    server_private_key=server_private_key,
                )
                fp, _ = measurement_file_obj.extract_configuration_file()

            self.assertEqual(_CONFIG_FILE_SIZE_LEN, len(fp.read()))
