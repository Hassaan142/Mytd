# -*- coding: utf-8 -*-

import datetime
import io
import os
import tempfile
from unittest import mock

import pytz
from django.contrib.gis.geos import Point
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from PIL import Image

from accounts.tests.factory import CustomerUserFactory
from measuring.data.models import AggDataForTerminatedUploads
from measuring.exceptions import (
    MeasurementUploadAlreadyExistsException,
    MeasuringInstrumentActivationMissingError,
)
from measuring.importing.argos import (
    ArgosDistance,
    ArgosPortLine,
    ArgosTrackCountingConfig,
)
from measuring.importing.tests.parsed_configs import PARSED_CONFIG_UNI_MENSA_1_2_0
from measuring.importing.tests.port_lines import (
    DISTANCES_MAUSPFAD,
    PORT_LINES_MAUSPFAD,
    PORT_LINES_UNI_MENSA_1_2_0,
)
from measuring.models import (
    ArgosMeasurement,
    ArgosMeasurementUpload,
    MeasuringInstrument,
    MeasuringSite,
)
from measuring.tests.factory import (
    ArgosMeasurementFactory,
    MeasuringInstrumentFactory,
    MeasuringSiteFactory,
)
from measuring.utils.datastructures import (
    MeasuringObjectMultiDirection,
    MeasuringObjectVehicleClass,
)


class ArgosMeasurementManagerModelImportFromFile(TestCase):
    EXPECTED_OBJECTS_FILE = "mauspfad_objects.json"

    def setUp(self) -> None:
        self._test_files_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)), "importing/tests"
        )
        self._measured_objects_file_path = os.path.join(
            self._test_files_path, self.EXPECTED_OBJECTS_FILE
        )

    def _load_measured_objects(self):
        with open(self._measured_objects_file_path, "r") as f:
            return AggDataForTerminatedUploads.objects.values_from_json(f.read())

    def to_sorted_list_of_dicts(self, data):
        return sorted(
            data,
            key=lambda x: (
                x["sampled_time"],
                x["vehicle_class"],
                x["origin"],
                x["destination"],
            ),
        )

    def _assert_measured_object_values(
        self, measurement_data_qs, assert_speed_is_none=False
    ):
        exp_measured_obj_values = self._load_measured_objects()
        if assert_speed_is_none:
            for obj in exp_measured_obj_values:
                obj["speed"] = 0.0
        measured_obj_values = list(
            measurement_data_qs.values(
                "sampled_time",
                "origin",
                "destination",
                "vehicle_class",
                "speed",
            )
        )

        self.assertEqual(
            self.to_sorted_list_of_dicts(exp_measured_obj_values),
            self.to_sorted_list_of_dicts(measured_obj_values),
        )


class ArgosMeasurementManagerCreateTests(TestCase):
    def test_create(self):
        creator = CustomerUserFactory(organization__max_quota=100)
        site = MeasuringSiteFactory(creator=creator)
        measurement = ArgosMeasurement.objects.create(
            creator=creator,
            direction_names={MeasuringObjectMultiDirection.N: "North"},
            snapshot_f=ContentFile(b""),
            measuring_site=site,
        )

        self.assertEqual(measurement.creator, creator)
        self.assertEqual(measurement.owner, creator.organization)
        self.assertEqual(measurement.measuring_site, site)
        self.assertEqual(measurement.coordinates, site.coordinates)
        self.assertEqual(
            measurement.direction_names,
            {
                "N": "North",
            },
        )
        self.assertTrue(measurement.snapshot.name.endswith("snapshot.jpg"))
        self.assertEqual(measurement.snapshot_width, None)
        self.assertEqual(measurement.snapshot_height, None)

    def test_create_with_measuring_site_kwargs(self):
        creator = CustomerUserFactory()
        coordinates = Point(6.958307, 50.941357, srid=4326)
        measurement = ArgosMeasurement.objects.create(
            creator=creator,
            coordinates=coordinates,
            measuring_site_kwargs={"name": "Test Site"},
        )
        self.assertEqual(measurement.creator, creator)
        self.assertEqual(measurement.coordinates, coordinates)

        self.assertTrue(
            MeasuringSite.objects.filter(
                name="Test Site",
                coordinates=coordinates,
                creator=creator,
                owner=creator.organization,
            ).exists()
        )

    def test_create_with_existing_site_in_radius(self):
        creator = CustomerUserFactory()
        coordinates = Point(6.958307, 50.941357, srid=4326)
        site = MeasuringSiteFactory(creator=creator, coordinates=coordinates)
        measurement = ArgosMeasurement.objects.create(
            creator=creator, coordinates=coordinates
        )
        self.assertEqual(measurement.creator, creator)
        self.assertEqual(measurement.measuring_site, site)
        self.assertEqual(measurement.coordinates, site.coordinates)


class ArgosMeasurementManagerModelImportFromMeasurementFileTests(
    ArgosMeasurementManagerModelImportFromFile
):
    def setUp(self) -> None:
        super().setUp()

        self._measurement_file_path = os.path.join(
            self._test_files_path, "mauspfad.argos"
        )
        self._measurement_file_path_wo_track_count_info = os.path.join(
            self._test_files_path, "mauspfad_wo_track_count_info.argos"
        )
        self._measurement_file_path_wo_track_count_info_and_pl = os.path.join(
            self._test_files_path, "mauspfad_wo_track_count_info_and_pl.argos"
        )
        self._measurement_file_path_w_empty_track_count_info = os.path.join(
            self._test_files_path, "mauspfad_w_empty_track_count_info.argos"
        )
        self._measurement_file_path_new_vehicle_class_names = os.path.join(
            self._test_files_path, "gummersbacher.argos"
        )
        self._measurement_file_path_check_versions = os.path.join(
            self._test_files_path, "dvk.argos"
        )
        self._measurement_file_path_old_versions = os.path.join(
            self._test_files_path, "dvk.argos"
        )
        self._measurement_file_path_new_versions = os.path.join(
            self._test_files_path, "rdp_analysis_ErftalTV_42.argos"
        )
        self._measurement_file_path_release_1_2_0 = os.path.join(
            self._test_files_path, "unimensa_v1.2.0.argos"
        )
        self._port_lines = [ArgosPortLine(**pl) for pl in PORT_LINES_MAUSPFAD]
        self._distances = [ArgosDistance(**d) for d in DISTANCES_MAUSPFAD]
        self._measuring_site = MeasuringSiteFactory()
        self._creator = CustomerUserFactory(organization__max_quota=100)

    @mock.patch("measuring.importing.argos.ArgosTrackingResultProcessor.count_tracks")
    @override_settings(
        MEDIA_ROOT=tempfile.gettempdir(), ARGOS_ALLOW_MISSING_SIGNATURE=True
    )
    def test_argos_measurement_file_import(self, mock_count_tracks):
        """
        Test importing an ARGOS measurement file.
        """
        measuring_instrument = MeasuringInstrumentFactory(
            serial="42",
            instrument_type="argos",
            owner=self._creator.organization,
            set_up_provision=True,
        )
        measurement = ArgosMeasurementFactory(
            creator=self._creator,
            direction_names={
                MeasuringObjectMultiDirection.N: "North",
                MeasuringObjectMultiDirection.NW: "North west",
            },
        )

        with open(self._measurement_file_path, "rb") as f:
            measurement.import_data_set_from_measurement_file(f)

        mock_count_tracks.assert_not_called()

        measurement.refresh_from_db()
        # this is the date from header in file
        # importing/tests/mauspfad.argos `time:
        # 2020-05-13 19:40:00.000000+00:00`
        # and which should be used as expected measurement start
        self.assertEqual(
            measurement.data_start,
            datetime.datetime(2020, 5, 13, 19, 40, tzinfo=pytz.UTC),
        )
        # since no header "end_time" is provided for old result files,
        # then the end_time will be time of the last object
        self.assertEqual(
            measurement.data_end,
            datetime.datetime(2020, 5, 13, 20, 9, 9, 100000, tzinfo=pytz.UTC),
        )
        self.assertEqual(measurement.data_count, 24)

        self.assertEqual(
            measurement.directions,
            [
                MeasuringObjectMultiDirection.SE,
                MeasuringObjectMultiDirection.NE,
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.NW,
            ],
        )
        self.assertEqual(
            measurement.direction_names,
            {"N": "North", "NW": "North west", "SE": "A", "NE": "B"},
        )
        self.assertTrue(measurement.snapshot.name.endswith("snapshot.jpg"))
        self.assertEqual(measurement.snapshot_width, 1280)
        self.assertEqual(measurement.snapshot_height, 720)
        self.assertEqual(measurement.creator, self._creator)
        self.assertEqual(measurement.owner, self._creator.organization)

        self.assertFalse(measurement.data_set.data_is_speed_measured)
        self.assertEqual(
            measurement.data_set.data_start,
            datetime.datetime(2020, 5, 13, 19, 40, tzinfo=pytz.UTC),
        )
        self.assertEqual(
            measurement.data_set.data_end,
            datetime.datetime(2020, 5, 13, 20, 9, 9, 100000, tzinfo=pytz.UTC),
        )
        self.assertEqual(measurement.data_set.data_count, 24)
        self.assertEqual(
            measurement.data_set.measuring_instrument, measuring_instrument
        )
        self.assertTrue(
            measurement.data_set.argos.snapshot.name.endswith("snapshot.jpg")
        )
        self.assertEqual(measurement.data_set.argos.snapshot_width, 1280)
        self.assertEqual(measurement.data_set.argos.snapshot_height, 720)
        self.assertEqual(measurement.data_set.argos.port_lines, self._port_lines)
        self.assertEqual(measurement.data_set.argos.distances, None)
        self.assertEqual(
            measurement.data_set.argos.directions,
            [
                MeasuringObjectMultiDirection.SE,
                MeasuringObjectMultiDirection.NE,
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.NW,
            ],
        )
        self.assertEqual(measurement.data_set.argos.data_source.creator, self._creator)
        self.assertEqual(
            measurement.data_set.argos.data_source.measurement_time,
            datetime.datetime(2020, 5, 13, 19, 40, tzinfo=pytz.UTC),
        )
        self.assertEqual(measurement.data_set.argos.data_source.name, "mauspfad")
        self.assertTrue(
            measurement.data_set.argos.data_source.tracking_results_file.name.endswith(
                "motresults.csv"
            )
        )
        self.assertTrue(
            measurement.data_set.argos.data_source.counting_results_file.name.endswith(
                "track_count_info.txt"
            )
        )
        self.assertTrue(
            measurement.data_set.argos.data_source.configuration_file.name.endswith(
                "configuration.xml"
            )
        )
        self.assertEqual(
            ArgosTrackCountingConfig(lines=self._port_lines),
            measurement.data_set.data_source.configuration_parsed,
        )
        self._assert_measured_object_values(measurement.data, assert_speed_is_none=True)

    def test_argos_measurement_file_import_new_release_1_2_0(self):
        """
        Test importing an ARGOS measurement file with new release 1.2.0.
        Especially check new configuration.xml parsing.
        """
        MeasuringInstrumentFactory(
            serial="AG0000048",
            instrument_type="argos",
            owner=self._creator.organization,
            set_up_provision=True,
        )
        measurement = ArgosMeasurementFactory(
            creator=self._creator,
            direction_names={
                MeasuringObjectMultiDirection.N: "North",
                MeasuringObjectMultiDirection.W: "West",
                MeasuringObjectMultiDirection.NE: "North East",
                MeasuringObjectMultiDirection.SE: "South East",
            },
            direction_names_pedestrians_cls={
                MeasuringObjectMultiDirection.E: "Right",
                MeasuringObjectMultiDirection.NE: "Top right",
                MeasuringObjectMultiDirection.SE: "Bottom right",
            },
        )

        with open(self._measurement_file_path_release_1_2_0, "rb") as f:
            measurement.import_data_set_from_measurement_file(f)

        measurement.refresh_from_db()

        self.assertEqual(
            measurement.direction_names,
            {"N": "North", "W": "West", "NE": "North East", "SE": "South East"},
        )
        self.assertEqual(
            measurement.direction_names_pedestrians_cls,
            {"E": "Right", "NE": "Top right", "SE": "Bottom right"},
        )
        self.assertEqual(
            [ArgosPortLine(**pl) for pl in PORT_LINES_UNI_MENSA_1_2_0],
            measurement.data_set.argos.port_lines,
        )
        self.assertEqual(
            PARSED_CONFIG_UNI_MENSA_1_2_0.pd_polygons,
            measurement.data_set.argos.polygons,
        )
        self.assertEqual(
            [
                MeasuringObjectMultiDirection.W,
                MeasuringObjectMultiDirection.SE,
                MeasuringObjectMultiDirection.NE,
                MeasuringObjectMultiDirection.N,
            ],
            measurement.data_set.argos.directions,
        )
        self.assertEqual(
            [
                MeasuringObjectMultiDirection.NE,
                MeasuringObjectMultiDirection.E,
                MeasuringObjectMultiDirection.SE,
            ],
            measurement.data_set.argos.directions_pedestrians_cls,
        )

        self.assertEqual(
            PARSED_CONFIG_UNI_MENSA_1_2_0,
            measurement.data_set.data_source.configuration_parsed,
        )

    @mock.patch("measuring.importing.argos.ArgosTrackingResultProcessor.count_tracks")
    @override_settings(
        MEDIA_ROOT=tempfile.gettempdir(), ARGOS_ALLOW_MISSING_SIGNATURE=True
    )
    def test_argos_measurement_file_with_versions_in_result_file(
        self, mock_count_tracks
    ):
        """
        Test importing an ARGOS measurement file.
        """
        measuring_instrument = MeasuringInstrumentFactory(
            serial="42",
            instrument_type="argos",
            owner=self._creator.organization,
            version="v0.0.138",
            set_up_provision=True,
        )
        measurement = ArgosMeasurementFactory(
            creator=self._creator,
            direction_names={
                MeasuringObjectMultiDirection.N: "North",
                MeasuringObjectMultiDirection.NW: "North west",
            },
        )

        with open(self._measurement_file_path_check_versions, "rb") as f:
            measurement.import_data_set_from_measurement_file(f)
        mock_count_tracks.assert_called()

        measurement.refresh_from_db()
        upload = ArgosMeasurementUpload.objects.get(data_set=measurement.data_set)
        self.assertEqual(upload.ui_version, "v0.0.149")
        self.assertEqual(upload.detector_version, "release-0.27")
        self.assertEqual(upload.tracking_version, "v7.6")
        self.assertEqual(upload.counting_version_on_upload, "v7.12")
        self.assertEqual(upload.counting_version, "v9.3.6")
        measuring_instrument.refresh_from_db()
        self.assertEqual(measuring_instrument.version, "v0.0.149")

    @mock.patch("measuring.importing.argos.ArgosTrackingResultProcessor.count_tracks")
    @override_settings(
        MEDIA_ROOT=tempfile.gettempdir(), ARGOS_ALLOW_MISSING_SIGNATURE=True
    )
    def test_argos_measurement_file_with_newer_versions_in_result_file(
        self, mock_count_tracks
    ):
        """
        Test importing an ARGOS measurement file with newer versions.
        """
        instrument: MeasuringInstrument = MeasuringInstrumentFactory(
            serial="42",
            instrument_type="argos",
            owner=self._creator.organization,
            version="v1.0.0",
            set_up_provision=True,
        )

        measurement_1 = ArgosMeasurementFactory(
            creator=self._creator,
            direction_names={
                MeasuringObjectMultiDirection.N: "North",
                MeasuringObjectMultiDirection.NW: "North west",
            },
        )

        with open(self._measurement_file_path_new_versions, "rb") as f:
            measurement_1.import_data_set_from_measurement_file(f)
        mock_count_tracks.assert_called()

        measurement_2 = ArgosMeasurementFactory(
            creator=self._creator,
            direction_names={
                MeasuringObjectMultiDirection.N: "North",
                MeasuringObjectMultiDirection.NW: "North west",
            },
        )

        with open(self._measurement_file_path_old_versions, "rb") as f:
            measurement_2.import_data_set_from_measurement_file(f)
        mock_count_tracks.assert_called()

        instrument.refresh_from_db()

        instrument_status = instrument.argos_status
        self.assertEqual(instrument.version, "v1.6.9")
        self.assertEqual(instrument_status.ui_version, None)
        self.assertEqual(instrument_status.detector_version, "v1.1.0")
        self.assertEqual(instrument_status.tracking_version, "v8.3.0")
        self.assertEqual(instrument_status.counting_version, "v9.1.0")

    @mock.patch("measuring.importing.argos.ArgosTrackingResultProcessor.count_tracks")
    @override_settings(
        MEDIA_ROOT=tempfile.gettempdir(), ARGOS_ALLOW_MISSING_SIGNATURE=True
    )
    def test_argos_measurement_file_wo_versions_in_result_file(self, mock_count_tracks):
        """
        Test importing an ARGOS measurement file.
        """
        MeasuringInstrumentFactory(
            serial="42",
            instrument_type="argos",
            owner=self._creator.organization,
            set_up_provision=True,
        )
        measurement: ArgosMeasurement = ArgosMeasurementFactory(
            creator=self._creator,
            direction_names={
                MeasuringObjectMultiDirection.N: "North",
                MeasuringObjectMultiDirection.NW: "North west",
            },
        )

        with open(self._measurement_file_path, "rb") as f:
            measurement.import_data_set_from_measurement_file(f)

        measurement.refresh_from_db()
        upload = ArgosMeasurementUpload.objects.get(data_set=measurement.data_set)
        self.assertEqual(upload.ui_version, None)
        self.assertEqual(upload.detector_version, None)
        self.assertEqual(upload.tracking_version, None)
        self.assertEqual(upload.counting_version, None)

    @mock.patch("measuring.importing.argos.ArgosTrackingResultProcessor.count_tracks")
    @override_settings(
        MEDIA_ROOT=tempfile.gettempdir(), ARGOS_ALLOW_MISSING_SIGNATURE=True
    )
    def test_argos_measurement_file_import_with_new_vehicle_class_names(
        self, mock_count_tracks
    ):
        """Test importing an ARGOS measurement file with new vehicle class names
        as of argos-ui release 0.0.109 (transporter-passenger previously
        transport-w-window and transporter-cargo previously transport-wo-window)"""
        MeasuringInstrumentFactory(
            serial="AG0000001",
            instrument_type="argos",
            owner=self._creator.organization,
            set_up_provision=True,
        )
        measurement = ArgosMeasurementFactory(
            creator=self._creator,
            direction_names={
                MeasuringObjectMultiDirection.N: "North",
                MeasuringObjectMultiDirection.NW: "North west",
            },
        )

        with open(self._measurement_file_path_new_vehicle_class_names, "rb") as f:
            measurement.import_data_set_from_measurement_file(f)

        measurement.refresh_from_db()
        self.assertEqual(measurement.data_count, 83)
        self.assertEqual(measurement.data_set.data_count, 83)
        data = list(measurement.data.values())
        self.assertEqual(
            data[-12]["vehicle_class"],
            MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW,
        )
        self.assertEqual(
            data[3]["vehicle_class"], MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW
        )

    @override_settings(
        MEDIA_ROOT=tempfile.gettempdir(), ARGOS_ALLOW_MISSING_SIGNATURE=True
    )
    def test_argos_measurement_file_import_when_track_count_info_missing(self):
        """
        Test importing an ARGOS measurement file when `track_count_info.txt` is missing.
        """
        MeasuringInstrumentFactory(
            serial="42",
            instrument_type="argos",
            owner=self._creator.organization,
            set_up_provision=True,
        )
        measurement = ArgosMeasurementFactory(creator=self._creator)

        with open(self._measurement_file_path_wo_track_count_info, "rb") as f:
            # Partner guessing uses `randrange`.
            with mock.patch("random.randrange", return_value=50):
                measurement.import_data_set_from_measurement_file(f)

        self.assertTrue(
            measurement.data_set.argos.data_source.counting_results_file.name.endswith(
                "track_count_info.txt"
            )
        )
        # start time should be equal to start_time header in
        # importing/tests/mauspfad_wo_track_count_info
        self.assertEqual(
            measurement.data_start,
            datetime.datetime(2020, 5, 13, 19, 40, tzinfo=pytz.UTC),
        )
        # missing end_time header in argos file
        # importing/tests/mauspfad_wo_track_count_info
        # end time will be the time of the last object
        self.assertEqual(
            measurement.data_end,
            datetime.datetime(2020, 5, 13, 20, 8, 26, 300000, tzinfo=pytz.UTC),
        )
        self.assertEqual(measurement.data_count, 2)
        self.assertEqual(
            measurement.directions,
            [
                MeasuringObjectMultiDirection.SE,
                MeasuringObjectMultiDirection.NE,
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.NW,
            ],
        )

    @override_settings(
        MEDIA_ROOT=tempfile.gettempdir(), ARGOS_ALLOW_MISSING_SIGNATURE=True
    )
    @mock.patch("measuring.importing.argos.ArgosTrackingResultProcessor.count_tracks")
    def test_argos_measurement_file_import_runs_counting_when_track_count_info_is_empty(
        self, mock_count_tracks
    ):
        """
        Test importing an ARGOS measurement file runs counting
        when `track_count_info.txt` is empty.
        """
        MeasuringInstrumentFactory(
            serial="42",
            instrument_type="argos",
            owner=self._creator.organization,
            set_up_provision=True,
        )
        measurement = ArgosMeasurementFactory(creator=self._creator)

        with open(self._measurement_file_path_w_empty_track_count_info, "rb") as f:
            measurement.import_data_set_from_measurement_file(f)

        mock_count_tracks.assert_called_once()

    @override_settings(
        MEDIA_ROOT=tempfile.gettempdir(), ARGOS_ALLOW_MISSING_SIGNATURE=True
    )
    def test_argos_measurement_file_import_when_configuration_port_lines_are_missing(
        self,
    ):
        """
        Test importing an ARGOS measurement file when port lines
        are missing from configuration file.
        """
        MeasuringInstrumentFactory(
            serial="42",
            instrument_type="argos",
            owner=self._creator.organization,
            set_up_provision=True,
        )
        measurement = ArgosMeasurementFactory(creator=self._creator)
        with open(self._measurement_file_path_wo_track_count_info_and_pl, "rb") as f:
            measurement.import_data_set_from_measurement_file(f)

        self.assertEqual(
            measurement.data_set.argos.data_source.counting_results_file.name, ""
        )
        self.assertEqual(
            measurement.data_start,
            datetime.datetime(2020, 5, 13, 19, 40, tzinfo=pytz.UTC),
        )
        self.assertEqual(measurement.data_end, None)
        self.assertEqual(measurement.data_count, 0)
        self.assertEqual(measurement.directions, [])
        self.assertEqual(measurement.data_set.argos.port_lines, None)

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_argos_measurement_file_import_with_coordinates_and_meta_data(self):
        """
        Test importing an ARGOS measurement file and overriding meta data from file
        by providing the data as function arguments
        """
        measuring_instrument = MeasuringInstrumentFactory(
            serial="AA1234",
            instrument_type="argos",
            owner=self._creator.organization,
            set_up_provision=True,
        )
        measurement = ArgosMeasurementFactory(creator=self._creator)
        with open(self._measurement_file_path, "rb") as f:
            measurement.import_data_set_from_measurement_file(
                f,
                measuring_instrument=measuring_instrument,
                snapshot_f=ContentFile(b""),
                distances=self._distances,
                directions=[
                    MeasuringObjectMultiDirection.N,
                    MeasuringObjectMultiDirection.S,
                    MeasuringObjectMultiDirection.W,
                ],
            )

        measurement.refresh_from_db()
        self.assertEqual(
            measurement.directions,
            [
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
                MeasuringObjectMultiDirection.W,
            ],
        )
        self.assertEqual(measurement.direction_names, {"N": "A", "S": "B", "W": "C"})
        self.assertTrue(measurement.snapshot.name.endswith("snapshot.jpg"))
        self.assertEqual(measurement.snapshot_width, None)
        self.assertEqual(measurement.snapshot_height, None)

        self.assertTrue(measurement.data_set.data_is_speed_measured)
        self.assertEqual(
            measurement.data_set.measuring_instrument, measuring_instrument
        )
        self.assertTrue(
            measurement.data_set.argos.snapshot.name.endswith("snapshot.jpg")
        )
        self.assertEqual(measurement.data_set.argos.snapshot_width, None)
        self.assertEqual(measurement.data_set.argos.snapshot_height, None)
        self.assertEqual(measurement.data_set.argos.port_lines, self._port_lines)
        self.assertEqual(measurement.data_set.argos.distances, self._distances)
        self.assertEqual(
            measurement.data_set.argos.directions,
            [
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.S,
                MeasuringObjectMultiDirection.W,
            ],
        )

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_argos_file_import_missing_instrument_activation_if_instrument_not_exists(
        self,
    ):
        """
        Test activation missing exception is raised if the measuring instrument does
        not exist
        """
        measurement = ArgosMeasurementFactory(creator=self._creator)
        with open(self._measurement_file_path, "rb") as f:
            with self.assertRaises(MeasuringInstrumentActivationMissingError):
                measurement.import_data_set_from_measurement_file(f)

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_argos_file_import_missing_instrument_activation_if_instrument_is_not_assigned(  # noqa: B950
        self,
    ):
        """
        Test activation missing exception is raised if the caller has no permissions on
        the instrument referenced by the import file
        """
        MeasuringInstrumentFactory(serial="42", instrument_type="argos", owner=None)
        measurement = ArgosMeasurementFactory(creator=self._creator)
        with open(self._measurement_file_path, "rb") as f:
            with self.assertRaises(MeasuringInstrumentActivationMissingError):
                measurement.import_data_set_from_measurement_file(f)

    @override_settings(ARGOS_ALLOW_MISSING_SIGNATURE=True)
    def test_argos_file_import_measurement_already_exists(self):
        """
        Test that exception is raised when importing an existing measurement
        """
        MeasuringInstrumentFactory(
            serial="42",
            instrument_type="argos",
            owner=self._creator.organization,
            set_up_provision=True,
        )
        measurement = ArgosMeasurementFactory(creator=self._creator)

        with open(self._measurement_file_path, "rb") as f:
            measurement.import_data_set_from_measurement_file(f)
            f.seek(0)
            with self.assertRaises(MeasurementUploadAlreadyExistsException):
                measurement.import_data_set_from_measurement_file(f)


class ArgosMeasurementManagerModelImportFromDataFileTests(
    ArgosMeasurementManagerModelImportFromFile
):
    EXPECTED_OBJECTS_FILE = "mauspfad_mod_objects.json"

    def setUp(self) -> None:
        super().setUp()

        self._track_count_info_file_path = os.path.join(
            self._test_files_path, "mauspfad/track_count_info_mod.txt"
        )

    def _create_snapshot_file(self):
        img_file = io.BytesIO()
        img = Image.new("RGB", (10, 10))
        img.save(img_file, "PNG")
        img_file.seek(0)
        return img_file

    def test_argos_data_file_import(self):
        """
        Test importing an ARGOS data file.
        """
        creator = CustomerUserFactory()
        measuring_instrument = MeasuringInstrumentFactory(
            instrument_type="argos", owner=creator.organization
        )
        measurement = ArgosMeasurementFactory(
            creator=creator,
        )
        snapshot_file = self._create_snapshot_file()
        expected_start = datetime.datetime(2020, 5, 13, 19, 40, tzinfo=pytz.UTC)
        port_lines = [ArgosPortLine(**pl) for pl in PORT_LINES_MAUSPFAD]
        distances = [ArgosDistance(**d) for d in DISTANCES_MAUSPFAD]

        with open(self._track_count_info_file_path, "rb") as f:
            measurement.import_data_set_from_data_file(
                f,
                measurement_time=expected_start,
                port_lines=port_lines,
                distances=distances,
                measuring_instrument=measuring_instrument,
                snapshot_f=snapshot_file,
            )

        measurement.refresh_from_db()
        # start time should be the same as the expected_start
        self.assertEqual(
            measurement.data_start,
            datetime.datetime(2020, 5, 13, 19, 40, tzinfo=pytz.UTC),
        )
        # end_time is not provided (for old result files),
        # it will be the time of the last object
        self.assertEqual(
            measurement.data_end,
            datetime.datetime(2020, 5, 13, 20, 9, 9, 100000, tzinfo=pytz.UTC),
        )
        self.assertEqual(measurement.data_count, 31)
        self.assertEqual(
            measurement.directions,
            [
                MeasuringObjectMultiDirection.SE,
                MeasuringObjectMultiDirection.NE,
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.NW,
            ],
        )
        self.assertTrue(measurement.snapshot.name.endswith("snapshot.jpg"))
        self.assertEqual(measurement.snapshot_width, 10)
        self.assertEqual(measurement.snapshot_height, 10)

        self.assertTrue(measurement.data_set.data_is_speed_measured)
        self.assertEqual(
            measurement.data_set.data_start,
            datetime.datetime(2020, 5, 13, 19, 40, tzinfo=pytz.UTC),
        )
        self.assertEqual(
            measurement.data_set.data_end,
            datetime.datetime(2020, 5, 13, 20, 9, 9, 100000, tzinfo=pytz.UTC),
        )
        self.assertEqual(measurement.data_set.data_count, 31)
        self.assertEqual(
            measurement.data_set.measuring_instrument, measuring_instrument
        )
        self.assertTrue(
            measurement.data_set.argos.snapshot.name.endswith("snapshot.jpg")
        )
        self.assertEqual(measurement.data_set.argos.snapshot_width, 10)
        self.assertEqual(measurement.data_set.argos.snapshot_height, 10)
        self.assertEqual(measurement.data_set.argos.port_lines, port_lines)
        self.assertEqual(measurement.data_set.argos.distances, distances)
        self.assertEqual(
            measurement.data_set.argos.directions,
            [
                MeasuringObjectMultiDirection.SE,
                MeasuringObjectMultiDirection.NE,
                MeasuringObjectMultiDirection.N,
                MeasuringObjectMultiDirection.NW,
            ],
        )

        self.assertEqual(
            measurement.data_set.argos.data_source.measurement_time, expected_start
        )
        self.assertTrue(
            measurement.data_set.argos.data_source.counting_results_file.name.endswith(
                "track_count_info.txt"
            )
        )
        self._assert_measured_object_values(measurement.data)


class ArgosMeasurementManagerGenerateFromRandomDataTests(TestCase):
    def test_create_argos_measurement_from_random_data(self):
        """
        Test measurement creation from random data
        """
        measurement = ArgosMeasurementFactory()
        directions = [
            MeasuringObjectMultiDirection.N,
            MeasuringObjectMultiDirection.S,
        ]
        start = datetime.datetime(2018, 10, 2, 6, tzinfo=pytz.utc)
        end = datetime.datetime(2018, 10, 2, 7, tzinfo=pytz.utc)

        mocked_data = [
            (
                start,
                directions.index(MeasuringObjectMultiDirection.N) + 1,
                directions.index(MeasuringObjectMultiDirection.S) + 1,
                MeasuringObjectVehicleClass.CAR,
                50.0,
            ),
            (
                end,
                directions.index(MeasuringObjectMultiDirection.S) + 1,
                directions.index(MeasuringObjectMultiDirection.N) + 1,
                MeasuringObjectVehicleClass.BUS,
                52.0,
            ),
        ]

        with mock.patch(
            "measuring.managers.generate_random_data",
            autospec=True,
            return_value=mocked_data,
        ) as random_data_generator_mock:
            measurement.create_data_set_from_random_data(
                start, end, directions=directions
            )

        random_data_generator_mock.assert_called()

        self.assertEqual(measurement.directions, directions)
        self.assertTrue(measurement.data_is_speed_measured)
        self.assertEqual(measurement.data_start, start)
        self.assertEqual(measurement.data_end, end)

        self.assertTrue(measurement.data_set.data_is_speed_measured)
        self.assertEqual(measurement.data_set.data_start, start)
        self.assertEqual(measurement.data_set.data_end, end)
        self.assertEqual(measurement.data_set.data_count, 2)
        self.assertEqual(measurement.data_set.measuring_instrument, None)
        self.assertEqual(measurement.data_set.argos.snapshot.name, "")
        self.assertEqual(measurement.data_set.argos.snapshot_width, None)
        self.assertEqual(measurement.data_set.argos.snapshot_height, None)
        self.assertEqual(measurement.data_set.argos.port_lines, None)
        self.assertEqual(measurement.data_set.argos.distances, None)
        self.assertEqual(measurement.data_set.argos.directions, directions)

        self.assertEqual(
            list(
                measurement.data.values_list(
                    "sampled_time",
                    "origin_id",
                    "destination_id",
                    "vehicle_class",
                    "speed",
                ).reverse()
            ),
            mocked_data,
        )
