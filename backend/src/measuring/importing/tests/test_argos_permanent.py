import dataclasses
import datetime
import json
import os.path
import typing
import uuid
from pathlib import Path
from unittest import mock

from django.core.exceptions import ValidationError
from django.db.models import Sum
from django.test import TestCase
from rest_framework import status
from rest_framework.response import Response

from accounts.tests.factory import DistributorUserFactory
from measuring.data.models import ArgosMeasurementObject
from measuring.importing.argos_permanent import (
    OutputDataTypes,
    import_streamed_counting_results,
)
from measuring.models import FailedMeasurementRecord, MeasurementDataSet
from measuring.tests.factory import ArgosMeasurementFactory, MeasuringInstrumentFactory
from measuring.tests.test_views import MeasuringAPIClient
from measuring.utils.datastructures import (
    ArgosPermanentImportProcessingStage,
    KinesisDataEntry,
)


class ArgosPermanentTests(TestCase):
    client_class = MeasuringAPIClient

    def setUp(self):
        tests_dir = str(Path(__file__).parent)

        self.superuser_distributor_dc = DistributorUserFactory(is_superuser=True)
        self.distributor_dc = self.superuser_distributor_dc.organization
        self.measuring_instrument = MeasuringInstrumentFactory(
            owner=self.distributor_dc,
            serial="42",
            instrument_type="argos",
            set_up_provision=True,
        )

        self.live_measurement_passages_filepath = os.path.join(
            tests_dir, "argos_permanent/turnich_passages.json"
        )
        self.live_measurement_id = "d25200bd-dfa8-4399-b58b-32e06a15d95c"
        self.live_measurement_outcomes = 56
        self.live_measurement_objects = 53

        self.scheduled_measurement_passages_filepath = os.path.join(
            tests_dir, "argos_permanent/scheduled_passages.json"
        )
        self.scheduled_measurement_id = "ba0891f1-54c5-4d87-a8e7-d6b4b1a6ced8"
        self.scheduled_measurement_objects = 241

    def _get_outcomes(
        self, path
    ) -> typing.Optional[typing.Dict[str, typing.List[KinesisDataEntry]]]:
        with open(path, "r") as outcomes_file:
            outcomes = json.load(outcomes_file)

        if not outcomes:
            return None

        outcomes = [json.loads(outcome["Data"]) for outcome in outcomes]
        measurement_outcomes = {}
        for outcome in outcomes:
            measurement_id = outcome["measurement_id"]
            if measurement_id not in measurement_outcomes:
                measurement_outcomes[measurement_id] = []
            measurement_outcomes[measurement_id].append(outcome)

        # noinspection PyArgumentList
        return {
            measurement_id: [KinesisDataEntry(**outcome) for outcome in outcomes]
            for measurement_id, outcomes in measurement_outcomes.items()
        }

    def test_can_import_live_measurement_outcomes_from_stream(self):
        """
        Messages are not really from stream,
          they are emulated how they would look if they were from stream
        """
        data_entries = self._get_outcomes(self.live_measurement_passages_filepath)
        import_streamed_counting_results(data_entries)

        qs = MeasurementDataSet.objects.filter(uuid=self.live_measurement_id)
        self.assertTrue(qs.exists())
        dataset: MeasurementDataSet = qs.first()
        self.assertEqual(
            dataset.argos.measurement_objects.count(),
            self.live_measurement_objects,
        )
        self.assertTrue(dataset.argos.is_endless)
        self.assertTrue(dataset.argos.is_streamed)
        # Test the heartbeat effect
        self.assertEqual(
            dataset.data_end,
            datetime.datetime.fromisoformat("2070-01-10T19:00:00+00:00"),
        )

    @mock.patch("measuring.tasks.merge_raw_s3_blocks_to_rdp_file.delay")
    def test_can_import_scheduled_measurement_outcomes_from_stream(
        self, mock_merge_raw_s3_blocks
    ):

        data_entries = self._get_outcomes(self.scheduled_measurement_passages_filepath)
        import_streamed_counting_results(data_entries)

        qs = MeasurementDataSet.objects.filter(uuid=self.scheduled_measurement_id)
        self.assertTrue(qs.exists())
        dataset: MeasurementDataSet = qs.first()
        total_scheduled_measurement_object = (
            dataset.argos.endless_measurement_objs.aggregate(
                objs_count=Sum("aggregated_amount")
            )["objs_count"]
        )
        self.assertEqual(
            total_scheduled_measurement_object,
            self.scheduled_measurement_objects,
        )
        self.assertFalse(dataset.argos.is_endless)
        self.assertTrue(dataset.argos.is_streamed)
        # Test the heartbeat effect
        self.assertEqual(
            dataset.data_end,
            datetime.datetime.fromisoformat("2024-05-21T08:03:00+00:00"),
        )
        self.assertTrue(mock_merge_raw_s3_blocks.called)

    def test_can_import_outcomes_from_multiple_streamed_measurements_in_batch(
        self,
    ):

        data_entries = self._get_outcomes(self.scheduled_measurement_passages_filepath)
        data_entries.update(self._get_outcomes(self.live_measurement_passages_filepath))
        import_streamed_counting_results(data_entries)

        qs = MeasurementDataSet.objects.filter(
            uuid__in=[self.scheduled_measurement_id, self.live_measurement_id]
        ).order_by("-id")
        self.assertTrue(qs.exists())
        self.assertEqual(qs.count(), 2)
        live_dataset: MeasurementDataSet = qs.first()
        self.assertEqual(
            live_dataset.argos.measurement_objects.count(),
            self.live_measurement_objects,
        )
        live_dataset: MeasurementDataSet = qs.filter(
            uuid=self.live_measurement_id
        ).first()
        self.assertEqual(
            live_dataset.argos.measurement_objects.count(),
            self.live_measurement_objects,
        )
        scheduled_dataset: MeasurementDataSet = qs.filter(
            uuid=self.scheduled_measurement_id
        ).first()
        total_scheduled_measurement_object = (
            scheduled_dataset.argos.endless_measurement_objs.aggregate(
                objs_count=Sum("aggregated_amount")
            )["objs_count"]
        )
        self.assertEqual(
            total_scheduled_measurement_object,
            self.scheduled_measurement_objects,
        )

    def test_will_gracefully_ignore_duplicate_objects(self):

        data_entries = self._get_outcomes(self.live_measurement_passages_filepath)
        measurement_id = self.live_measurement_id

        [
            data_entries[measurement_id].append(duplicate_entry)
            for duplicate_entry in data_entries[measurement_id][:20]
        ]
        self.assertEqual(
            len(data_entries[measurement_id]),
            self.live_measurement_outcomes + 20,
        )

        import_streamed_counting_results(data_entries)

        qs = MeasurementDataSet.objects.filter(uuid=measurement_id)
        self.assertTrue(qs.exists())
        dataset: MeasurementDataSet = qs.first()
        self.assertEqual(
            dataset.argos.measurement_objects.count(),
            self.live_measurement_objects,
        )

    def test_will_import_without_snapshot_and_receive_it_later(self):

        data_entries = self._get_outcomes(self.live_measurement_passages_filepath)
        measurement_id = self.live_measurement_id
        snapshot_entry = {measurement_id: [data_entries[measurement_id].pop(1)]}

        self.assertNotIn(
            OutputDataTypes.SNAPSHOT.value,
            [entry.data_type for entry in data_entries[measurement_id]],
        )
        self.assertEqual(
            OutputDataTypes.SNAPSHOT.value,
            snapshot_entry[measurement_id][0].data_type,
        )

        import_streamed_counting_results(data_entries)

        qs = MeasurementDataSet.objects.filter(uuid=measurement_id)
        self.assertTrue(qs.exists())
        dataset: MeasurementDataSet = qs.first()
        self.assertEqual(dataset.argos.snapshot.name, "")

        import_streamed_counting_results(snapshot_entry)
        dataset.refresh_from_db()
        self.assertIsNotNone(dataset.argos.snapshot.name)
        self.assertNotEqual(dataset.argos.snapshot.name, "")

    def test_error_in_dataset_creation_stage_adds_database_record_of_error(
        self,
    ):
        """
        Simple way to force an error at this stage is to have no measuring instrument
        """
        data_entries = self._get_outcomes(self.live_measurement_passages_filepath)
        # Change instrument id to an instrument that does not exist
        # noinspection PyArgumentList,PyDataclass
        data_entries = {
            measurement_id: [
                KinesisDataEntry(**{**dataclasses.asdict(entry), "device_id": "43"})
                for entry in entries
            ]
            for measurement_id, entries in data_entries.items()
        }
        import_streamed_counting_results(data_entries)

        self.assertFalse(
            MeasurementDataSet.objects.filter(uuid=self.live_measurement_id).exists()
        )
        qs = FailedMeasurementRecord.objects.filter()
        self.assertTrue(qs.exists())
        failed_measurement_record: FailedMeasurementRecord = qs.first()
        self.assertEqual(
            len(failed_measurement_record.object_entries),
            self.live_measurement_outcomes,
        )
        self.assertEqual(
            failed_measurement_record.exc_message,
            "MeasuringInstrument matching query does not exist.",
        )
        self.assertEqual(failed_measurement_record.exc_type, "DoesNotExist")
        self.assertEqual(
            failed_measurement_record.import_stage,
            ArgosPermanentImportProcessingStage.CREATE_MEASUREMENT,
        )

    def test_error_handled_when_configuration_is_not_found(self):
        """
        Simple way to force an error at this stage is to have no measuring instrument
        """
        MeasuringInstrumentFactory(
            owner=self.distributor_dc,
            serial="TEST",
            instrument_type="argos",
            set_up_provision=True,
        )
        data_entries = self._get_outcomes(self.live_measurement_passages_filepath)
        del data_entries[self.live_measurement_id][0]
        import_streamed_counting_results(data_entries)

        self.assertFalse(
            MeasurementDataSet.objects.filter(uuid=self.live_measurement_id).exists()
        )
        qs = FailedMeasurementRecord.objects.filter()
        self.assertTrue(qs.exists())
        failed_measurement_record: FailedMeasurementRecord = qs.first()
        self.assertEqual(
            len(failed_measurement_record.object_entries),
            self.live_measurement_outcomes - 1,
        )
        self.assertEqual(
            failed_measurement_record.exc_message,
            "No configuration found in batch. Configuration must be present in the"
            " stream before data events.",
        )
        self.assertEqual(
            failed_measurement_record.exc_type,
            "RecordProcessorConfigurationMissingException",
        )
        self.assertEqual(
            failed_measurement_record.import_stage,
            ArgosPermanentImportProcessingStage.CREATE_MEASUREMENT,
        )

    def test_error_handled_when_objects_are_not_formated_properly(self):
        """
        Simple way to force an error at this stage is to have no measuring instrument
        """
        data_entries = self._get_outcomes(self.live_measurement_passages_filepath)
        data_entries[self.live_measurement_id][3].data = None
        import_streamed_counting_results(data_entries)

        self.assertTrue(
            MeasurementDataSet.objects.filter(uuid=self.live_measurement_id).exists()
        )
        qs = FailedMeasurementRecord.objects.filter()
        self.assertTrue(qs.exists())
        failed_measurement_record: FailedMeasurementRecord = qs.last()
        self.assertEqual(len(failed_measurement_record.object_entries), 1)
        self.assertEqual(
            failed_measurement_record.import_stage,
            ArgosPermanentImportProcessingStage.PRE_PROCESS_RECORDS,
        )

        data_entries = self._get_outcomes(self.live_measurement_passages_filepath)
        with mock.patch.object(ArgosMeasurementObject, "full_clean") as mock_full_clean:
            mock_full_clean.side_effect = ValidationError("Full Clean Fake")
            import_streamed_counting_results(data_entries)
            failed_measurement_record: FailedMeasurementRecord = qs.last()
            self.assertEqual(
                failed_measurement_record.exc_message, "['Full Clean Fake']"
            )
            self.assertEqual(failed_measurement_record.exc_type, "ValidationError")
            self.assertEqual(
                failed_measurement_record.import_stage,
                ArgosPermanentImportProcessingStage.CLEAN_MEASUREMENT_OBJECTS,
            )

        with mock.patch.object(
            ArgosMeasurementObject.objects, "bulk_create"
        ) as mock_bulk_create:
            mock_bulk_create.side_effect = ValidationError("Bulk Create Fake")
            import_streamed_counting_results(data_entries)
            failed_measurement_record: FailedMeasurementRecord = qs.last()
            self.assertEqual(
                failed_measurement_record.exc_message, "['Bulk Create Fake']"
            )
            self.assertEqual(failed_measurement_record.exc_type, "ValidationError")
            self.assertEqual(
                failed_measurement_record.import_stage,
                ArgosPermanentImportProcessingStage.BULK_INSERT_RECORDS,
            )

    def test_cannot_delete_unfinished_measurements(self):
        measurement_id = str(uuid.uuid4())
        measurement = ArgosMeasurementFactory(
            data_set=True,
            data_set__uuid=measurement_id,
            data_set__is_streamed=True,
            data_set__is_endless=True,
        )
        self.client.force_authenticate(self.superuser_distributor_dc)
        response: Response = self.client.delete_argos_measurement(measurement.pk)
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

        measurement = ArgosMeasurementFactory(
            data_set=True,
            data_set__uuid=measurement_id,
            data_set__is_streamed=True,
            data_set__is_endless=False,
            data_set__data_start=datetime.datetime.now() - datetime.timedelta(days=2),
            data_set__data_end=datetime.datetime.now(),
        )
        response: Response = self.client.delete_argos_measurement(measurement.pk)
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

        measurement = ArgosMeasurementFactory(
            data_set=True,
            data_set__uuid=measurement_id,
            data_set__is_streamed=True,
            data_set__is_endless=False,
            data_set__data_start=datetime.datetime.now() - datetime.timedelta(days=2),
            data_set__data_end=datetime.datetime.now() - datetime.timedelta(days=1),
        )
        response: Response = self.client.delete_argos_measurement(measurement.pk)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
