import datetime
import typing

from django.apps import apps
from django.db import models
from django.test import TestCase
from django.utils import timezone

from measuring.models import ArgosMeasurementUpload, ArgosMeasurement
from measuring.tests.factory import ArgosMeasurementFactory
from utils.django.fields import ExpiryFileField


class DeleteExpiredFilesTest(TestCase):
    def test_expiry_file_field_knows_its_model_created_at_field(self):
        self.assertEqual(
            ArgosMeasurementUpload.tracking_results_file.field.model_created_at_field_name,
            "uploaded_at",
        )

        for model in apps.get_models():
            model: typing.Type[models.Model] = model
            for field in model._meta.get_fields():
                if isinstance(field, ExpiryFileField):
                    field: ExpiryFileField = field
                    self.assertTrue(field.model_created_at_field_name)

        measurement: ArgosMeasurement = ArgosMeasurementFactory(
            data_set__data_source_type=ArgosMeasurementUpload.DATA_SOURCE_TYPE,
            upload=True,
        )
        self.assertEqual(
            measurement.data_set.upload.tracking_results_file.field.model_created_at_field_name,
            "uploaded_at",
        )

    def test_expiry_file_field_knows_if_its_expired(self):
        measurement: ArgosMeasurement = ArgosMeasurementFactory(
            data_set__data_source_type=ArgosMeasurementUpload.DATA_SOURCE_TYPE,
            upload=True,
            upload__tracking_results_file__data="\n".join(
                [
                    "frame_num, track_id, position.x, position.y, bbox.width, bbox.height, local_propability, class_id, -1, -1, -1, consecutive_invisible_count, track_position_type, nearest_port_distance, nearest_port_number, timestamp, optflow.x, optflow.y, kalman_pos.x, kalman_pos.y, kalman_velocity.x, kalman_velocity.y",
                    "10, 0, 0.905859, 0.664583, 0.185156, 0.351389, 0.851618, 1, -1, -1, -1, 0, 0, 3.40282e+38, -1, 00:00:00.485, 0.905859, 0.664583, 0.905859, 0.664583, 0, 0,",
                    "",
                ]
            ),
        )

        upload = measurement.data_set.upload
        self.assertFalse(upload.tracking_results_file.has_expired)
        upload.uploaded_at = timezone.now() - datetime.timedelta(days=95)
        self.assertTrue(upload.tracking_results_file.has_expired)
