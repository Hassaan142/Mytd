# -*- coding: utf-8 -*-
import datetime
import io
import os
from unittest import mock

import pytz
from django.core import mail
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import TestCase, override_settings
from django.utils import timezone

from measuring.data.models import ArgosMeasurementObject
from measuring.importing.argos import ArgosMeasurementFile
from measuring.models import (
    ArgosMeasurement,
    ArgosMeasurementUpload,
    Measurement,
    MeasuringInstrument,
    MeasuringSite,
)
from measuring.tasks import (
    auto_terminate_overdue_measurements,
    clean_tusd_files,
    delete_expired_files,
    delete_measurement,
    delete_measuring_instrument,
    delete_measuring_site,
    download_measuring_site_static_map,
)
from measuring.tests.factory import (
    ArgosMeasurementFactory,
    MeasuringInstrumentFactory,
    MeasuringSiteFactory,
)
from reporting.models import Report
from utils.tusd import create_tusd_upload_from_file, tusd_files_exist


class DeleteExpiredFilesTest(TestCase):
    @override_settings(RECOUNTING_FILES_RETENTION_DAYS=90, RECOUNTING_COOLDOWN_DAYS=30)
    def test_delete_expired_files(self):
        measurement: ArgosMeasurement = ArgosMeasurementFactory(
            data_set__data_source_type=ArgosMeasurementUpload.DATA_SOURCE_TYPE,
            upload=True,
            upload__tracking_results_file__data="\n".join(
                [
                    (
                        "frame_num, track_id, position.x, position.y, bbox.width,"
                        " bbox.height, local_propability, class_id, -1, -1, -1,"
                        " consecutive_invisible_count, track_position_type,"
                        " nearest_port_distance, nearest_port_number, timestamp,"
                        " optflow.x, optflow.y, kalman_pos.x, kalman_pos.y,"
                        " kalman_velocity.x, kalman_velocity.y"
                    ),
                    (
                        "10, 0, 0.905859, 0.664583, 0.185156, 0.351389, 0.851618, 1,"
                        " -1, -1, -1, 0, 0, 3.40282e+38, -1, 00:00:00.485, 0.905859,"
                        " 0.664583, 0.905859, 0.664583, 0, 0,"
                    ),
                    "",
                ]
            ),
            upload__counting_results_file__data="\n".join(
                [
                    '00:01:23.234 "Charlie" 00:01:25.865 "Bravo" "car" 100',
                    '00:01:24.543 "Delta" 00:01:26.934 "Alpha" "car" 100',
                    '48:01:24 "Delta" 48:01:26 "Alpha" "car" 100',
                ]
            ),
        )

        # Only pass soft limit
        upload = measurement.data_set.upload
        upload.uploaded_at = timezone.now() - datetime.timedelta(days=35)
        upload.save()
        delete_expired_files()
        upload.refresh_from_db()
        self.assertTrue(upload.tracking_results_file)
        self.assertFalse(upload.can_be_recounted)
        self.assertTrue(upload.counting_results_file)

        # Pass the hard limit
        upload = measurement.data_set.upload
        upload.uploaded_at = timezone.now() - datetime.timedelta(days=95)
        upload.save()

        delete_expired_files()
        upload.refresh_from_db()
        self.assertFalse(upload.tracking_results_file)
        self.assertFalse(upload.can_be_recounted)
        self.assertTrue(upload.counting_results_file)


class MeasurementTasksTests(TestCase):
    def setUp(self) -> None:
        self.base_file_path = os.path.join(
            os.path.dirname(__file__), "../importing/tests/"
        )

    def test_task_delete_measurement_deleting_measurement(self):
        """
        Test the 'delete_measurement' task runs on a Measurement
        which is in the deletion process.
        """
        measurement = ArgosMeasurementFactory(
            is_being_deleted=True, data_set__data_count=10, reports=2
        )

        reports_qs = Report.objects.filter(measurement=measurement)
        data_qs = ArgosMeasurementObject.objects.filter(
            data_set__measurement=measurement
        )
        measurement_qs = Measurement.objects.filter(pk=measurement.pk)

        # Assure associated data exists
        self.assertTrue(reports_qs.exists())
        self.assertTrue(data_qs.exists())
        self.assertTrue(measurement_qs.exists())

        delete_measurement.run(measurement.id)

        # Assure associated data has been deleted
        self.assertFalse(reports_qs.exists())
        self.assertFalse(data_qs.exists())
        self.assertFalse(measurement_qs.exists())

    def test_task_delete_measurement_deleting_measurement_with_files(self):
        measurement = ArgosMeasurementFactory(
            is_being_deleted=True,
            data_set__data_count=1,
            data_set__data_source_type=ArgosMeasurementUpload.DATA_SOURCE_TYPE,
            upload__tracking_results_file__from_path=os.path.join(
                self.base_file_path, "motresults.csv"
            ),
            upload__counting_results_file__data="\n".join(
                [
                    '00:01:23.234 "Charlie" 00:01:25.865 "Bravo" "car" 100',
                    '00:01:24.543 "Delta" 00:01:26.934 "Alpha" "car" 100',
                    '48:01:24 "Delta" 48:01:26 "Alpha" "car" 100',
                ]
            ),
            upload__configuration_file__from_path=os.path.join(
                self.base_file_path, "mauspfad/configuration.xml"
            ),
            upload__measurement_time=datetime.datetime(
                2018, 9, 27, 14, 10, tzinfo=pytz.utc
            ),
        )
        upload = measurement.data_set.data_source
        upload.tracking_results_file.save(
            "motresults.csv",
            ContentFile("header_field,header_field2,...", "motresults.csv"),
        )
        self.assertTrue(os.path.exists(upload.tracking_results_file.path))
        delete_measurement.run(measurement.id)
        # MOT file will be deleted together with measurement
        self.assertFalse(os.path.exists(upload.tracking_results_file.path))

    def test_task_delete_measurement_deleting_measurement_without_any_relations(self):
        """
        Test the 'delete_measurement' task on a measurement that has no relational
        data associated with itself.
        """
        measurement = ArgosMeasurementFactory(is_being_deleted=True)

        self.assertFalse(Report.objects.filter(measurement=measurement).exists())
        self.assertFalse(
            ArgosMeasurementObject.objects.filter(
                data_set__measurement=measurement
            ).exists()
        )

        delete_measurement.run(measurement.id)

        self.assertFalse(Measurement.objects.filter(pk=measurement.pk).exists())

    def test_task_delete_measurement_deleting_measurement_sends_email(self):
        """
        Test the 'delete_measurement' task runs on a Measurement
        which is in the deletion process. An email will be generated if an email
        address is given.
        """
        measurement = ArgosMeasurementFactory(is_being_deleted=True)
        delete_measurement.run(measurement.id, "email@company.com")
        # Assure eMail was sent.
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["email@company.com"])

    def test_task_auto_terminate_overdue_measurements_calls_merge_s3_rdp_blocks_task(
        self,
    ):
        """
        Test if the auto-termination function calls merge s3 rdp blocks task.
        Again, the idea is to explicitly change these tests if the settings for time
        deltas regarding streamed measurements change
        """
        # noinspection PyTypeChecker
        measurement = ArgosMeasurementFactory(
            data_set__is_streamed=True,
            data_set__is_endless=False,
            data_set__data_start=timezone.now() - datetime.timedelta(days=2),
            data_set__data_end=timezone.now() - datetime.timedelta(days=1),
        )
        with mock.patch(
            "measuring.tasks.merge_raw_s3_blocks_to_rdp_file.delay"
        ) as merge_raw_s3_blocks_to_rdp_file_mock:
            auto_terminate_overdue_measurements.run()
            self.assertTrue(merge_raw_s3_blocks_to_rdp_file_mock.called)
            measurement.delete()
        # noinspection PyTypeChecker
        measurement = ArgosMeasurementFactory(
            data_set__is_streamed=True,
            data_set__is_endless=False,
            data_set__data_start=timezone.now() - datetime.timedelta(days=2),
            data_set__data_end=timezone.now(),
        )
        with mock.patch(
            "measuring.tasks.merge_raw_s3_blocks_to_rdp_file.delay"
        ) as merge_raw_s3_blocks_to_rdp_file_mock:
            auto_terminate_overdue_measurements.run()
            self.assertFalse(merge_raw_s3_blocks_to_rdp_file_mock.called)
            measurement.delete()

        # Already terminated file
        ArgosMeasurementFactory(
            data_set__is_streamed=True,
            data_set__is_endless=False,
            data_set__data_start=timezone.now() - datetime.timedelta(days=2),
            data_set__data_end=timezone.now() - datetime.timedelta(days=1),
            data_set__data_source_type=ArgosMeasurementUpload.DATA_SOURCE_TYPE,
            upload__name="Test upload",
            upload__tracking_results_file=ContentFile(
                "", name=ArgosMeasurementFile.RDP_RESULTS_FILE_NAME
            ),
        )
        with mock.patch(
            "measuring.tasks.merge_raw_s3_blocks_to_rdp_file.delay"
        ) as merge_raw_s3_blocks_to_rdp_file_mock:
            self.assertFalse(merge_raw_s3_blocks_to_rdp_file_mock.called)


class MeasuringSiteTasksTests(TestCase):
    def test_task_delete_measuring_site_deleting_measuring_site(self):
        """
        Test the 'delete_measuring_site' task runs on a MeasuringSite
        which is in the deletion process.
        """
        measuring_site = MeasuringSiteFactory(is_being_deleted=True)
        ArgosMeasurementFactory.create_batch(
            size=2, measuring_site=measuring_site, data_set__data_count=10, reports=2
        )

        reports_qs = Report.objects.filter(measurement__measuring_site=measuring_site)
        data_qs = ArgosMeasurementObject.objects.filter(
            data_set__measurement__measuring_site=measuring_site
        )
        measurements_qs = Measurement.objects.filter(measuring_site=measuring_site)
        measuring_site_qs = MeasuringSite.objects.filter(pk=measuring_site.pk)

        # Assure some Measurement, Report and ArgosMeasurementObject data
        # associated with the MeasuringSite is there
        self.assertTrue(reports_qs.exists())
        self.assertTrue(data_qs.exists())
        self.assertTrue(measurements_qs.exists())
        self.assertTrue(measuring_site_qs.exists())

        delete_measuring_site.run(measuring_site.id)

        # Assure all Measurement, Report and ArgosMeasurementObject data
        # associated with the MeasuringSite was deleted
        self.assertFalse(reports_qs.exists())
        self.assertFalse(data_qs.exists())
        self.assertFalse(measurements_qs.exists())
        self.assertFalse(measuring_site_qs.exists())

    def test_task_delete_measuring_site_deleting_measuring_site_sends_email(self):
        """
        Test the 'delete_measuring_site' task runs on a MeasuringSite
        which is in the deletion process. An email will be generated if an email
        address is given.
        """
        measuring_site = MeasuringSiteFactory(is_being_deleted=True)
        delete_measuring_site.run(measuring_site.id, "email@company.com")
        # Assure eMail was sent.
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["email@company.com"])

    @mock.patch(
        "measuring.models.get_static_map_with_centered_marker",
        autospec=True,
        return_value=io.BytesIO(b"test"),
    )
    def test_task_download_measuring_site_static_map(self, download_static_map_mock):
        """Test that the"""
        measuring_site = MeasuringSiteFactory()
        download_measuring_site_static_map.run(measuring_site.id)
        measuring_site.refresh_from_db()

        download_static_map_mock.assert_called_once()
        with measuring_site.static_map.open("rb") as f:
            self.assertTrue(f.read, "test")


class MeasuringInstrumentTasksTests(TestCase):
    @mock.patch("measuring.models.MeasuringInstrument.deprovision")
    def test_task_delete_measuring_instrument_deleting_measuring_instrument(
        self, deprovision_mock
    ):
        """
        Test the 'delete_measuring_instrument' task runs on a MeasuringInstrument
        which is in the deletion process.
        """
        measuring_instrument = MeasuringInstrumentFactory(is_being_deleted=True)
        ArgosMeasurementFactory.create_batch(
            size=2,
            data_set__data_count=10,
            data_set__measuring_instrument=measuring_instrument,
            reports=2,
        )

        reports_qs = Report.objects.filter(
            measurement__data_sets__measuring_instrument=measuring_instrument
        )
        data_qs = ArgosMeasurementObject.objects.filter(
            data_set__measuring_instrument=measuring_instrument
        )
        measurements_qs = Measurement.objects.filter(
            data_sets__measuring_instrument=measuring_instrument
        )
        measuring_instrument_qs = MeasuringInstrument.objects.filter(
            pk=measuring_instrument.pk
        )

        # Assure some Measurement, Report and ArgosMeasurementObject data
        # associated with the MeasuringSite is there
        self.assertTrue(reports_qs.exists())
        self.assertTrue(data_qs.exists())
        self.assertTrue(measurements_qs.exists())
        self.assertTrue(measuring_instrument_qs.exists())

        delete_measuring_instrument.run(measuring_instrument.id)

        # Assure all Measurement, Report and ArgosMeasurementObject data
        # associated with the MeasuringInstrument was deleted
        self.assertFalse(reports_qs.exists())
        self.assertFalse(data_qs.exists())
        self.assertFalse(measurements_qs.exists())
        self.assertFalse(measuring_instrument_qs.exists())
        self.assertTrue(deprovision_mock.called)

    def test_task_del_measuring_instrument_deleting_measuring_instruments_sends_email(
        self,
    ):
        """
        Test the 'delete_measuring_instrument' task runs on a MeasuringInstrument
        which is in the deletion process. An email will be generated if an email
        address is given.
        """
        measuring_instrument = MeasuringInstrumentFactory(is_being_deleted=True)
        delete_measuring_instrument.run(measuring_instrument.id, "email@company.com")
        # Assure eMail was sent.
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["email@company.com"])


class TusdCleanFilesTasksTests(TestCase):

    fpath_mauspfad = os.path.join(
        os.path.dirname(os.path.dirname(__file__)), "importing/tests/mauspfad.argos"
    )
    fpath_lothringer = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "importing/tests/lothringerstr.argos",
    )

    @mock.patch(
        "django.utils.timezone.now",
        mock.Mock(
            return_value=datetime.datetime(2022, 7, 26, 16, 0, 4, tzinfo=pytz.UTC)
        ),
    )
    def test_clean_only_files_which_are_expired(self):
        """
        Test that the task for cleaning the tusd files only cleans files that
        are older than the retention.
        """
        tus_filename_mauspfad = create_tusd_upload_from_file(self.fpath_mauspfad)
        tus_filename_lothringer = create_tusd_upload_from_file(self.fpath_lothringer)

        def get_created_time_mocked(filename):
            if tus_filename_mauspfad in filename:
                return timezone.now()
            return timezone.now() - datetime.timedelta(hours=2)

        with mock.patch.object(
            default_storage, "get_created_time", new=get_created_time_mocked
        ):
            clean_tusd_files.run(retention=datetime.timedelta(hours=1))
        self.assertTrue(tusd_files_exist(tus_filename_mauspfad))
        self.assertFalse(tusd_files_exist(tus_filename_lothringer))
