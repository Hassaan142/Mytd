import datetime

from django.test import TestCase
from django.utils import timezone

from measuring.data.models import ArgosMeasurementObject
from measuring.tests.factory import ArgosMeasurementFactory
from measuring.utils.datastructures import (
    MeasuringObjectMultiDirection,
    MeasuringObjectVehicleClass,
)


class ArgosMeasurementObjectModelTests(TestCase):
    def setUp(self) -> None:
        self.measurement = ArgosMeasurementFactory(
            data_set=True,
            direction_names={
                MeasuringObjectMultiDirection.N: "North",
                MeasuringObjectMultiDirection.NW: "North west",
            },
        )

    def test_qualifier(self):
        """
        Test qualifier creation / querying separately because of the
        underlying custom field
        """
        vehicle = ArgosMeasurementObject.objects.create(
            data_set=self.measurement.data_set,
            timestamp=timezone.now() - datetime.timedelta(days=1),
            vehicle_class=MeasuringObjectVehicleClass.CAR,
            origin_id=1,
            destination_id=2,
            speed=30,
            qualifier=0.345,
            object_id=2,
        )
        self.assertEqual(vehicle.qualifier, 0.345)
        self.assertEqual(
            ArgosMeasurementObject.objects.filter(
                data_set=self.measurement.data_set, qualifier=0.345
            ).values()[0]["data_set"],
            vehicle.data_set.id,
        )

    def test_qualifier_rounding(self):
        """
        Test qualifier creation / querying separately because of the underlying
        custom field
        """
        vehicle = ArgosMeasurementObject.objects.create(
            data_set=self.measurement.data_set,
            timestamp=timezone.now() - datetime.timedelta(days=1),
            vehicle_class=MeasuringObjectVehicleClass.CAR,
            origin_id=1,
            destination_id=2,
            speed=30,
            qualifier=0.345987,
            object_id=1,
        )

        vehicle = ArgosMeasurementObject.objects.filter(
            data_set=self.measurement.data_set
        ).values()[0]
        self.assertEqual(vehicle["qualifier"], 0.346)
