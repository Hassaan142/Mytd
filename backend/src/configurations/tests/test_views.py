# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import datetime

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.reverse import reverse
from rest_framework.test import APIClient, APITestCase

from measuring.utils.datastructures import MeasuringObjectVehicleClass, VehicleGroup
from utils.tests import AuthAPIClientMixin
from configurations.models import Configuration
from organizations.models import Customer, Distributor


class ConfigurationsAPIClientMixin(object):
    """
    API client functionality for configurations app
    """

    def get_configuration(self):
        url = reverse('v1:configurations:configuration-detail')
        return self.get(url)

    def change_configuration(self, **kwargs):
        url = reverse('v1:configurations:configuration-detail')
        return self.patch(url, data=kwargs, format='json')


class ConfigurationsAPIClient(AuthAPIClientMixin, ConfigurationsAPIClientMixin, APIClient):
    """
    API client for configurations app
    """


class AccountsAPITests(APITestCase):
    client_class = ConfigurationsAPIClient

    def setUp(self):
        self.customer = Customer.objects.create(
            name='DC Customer', parent_distributor=Distributor.objects.get()
        )
        self.user = get_user_model().objects.create_user(
            'test-user@test-customer.com', 'password', organization=self.customer
        )

    def test_can_retrieve_configuration(self):
        """
        Test that a user can retrieve his configuration
        """
        self.client.force_authenticate(self.user)
        response = self.client.get_configuration()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(set(response.data), {
            'url',
            'user',
            'day_times',
            'percentiles',
            'speed_intervals',
            'speed_metric',
            'vehicle_groups'
        })
        self.assertEqual(response.data['url'], response.wsgi_request.build_absolute_uri(
                reverse('v1:configurations:configuration-detail')))
        self.assertEqual(response.data['user'], response.wsgi_request.build_absolute_uri(
                reverse('v1:accounts:user-detail', kwargs={'pk': self.user.pk})))
        self.assertEqual(response.data['day_times'], {
            'morning': ['05:00:00', '12:00:00'],
            'afternoon': ['12:00:00', '17:00:00'],
            'evening': ['17:00:00', '21:00:00', ],
            'night': ['21:00:00', '05:00:00', ],
        })
        self.assertEqual(response.data['percentiles'], [15, 50, 85])
        self.assertEqual(response.data['speed_intervals'], [
            {'order': 0, 'name': '10 km/h', 'start': 0, 'end': 10},
            {'order': 1, 'name': '20 km/h', 'start': 11, 'end': 20},
            {'order': 2, 'name': '30 km/h', 'start': 21, 'end': 30},
            {'order': 3, 'name': '40 km/h', 'start': 31, 'end': 40},
            {'order': 4, 'name': '50 km/h', 'start': 41, 'end': 50},
            {'order': 5, 'name': '60 km/h', 'start': 51, 'end': 60},
            {'order': 6, 'name': '70 km/h', 'start': 61, 'end': 70},
            {'order': 7, 'name': '80 km/h', 'start': 71, 'end': 80},
            {'order': 8, 'name': '90 km/h', 'start': 81, 'end': 90},
            {'order': 9, 'name': '100 km/h', 'start': 91, 'end': 100},
            {'order': 10, 'name': '110 km/h', 'start': 101, 'end': 110},
            {'order': 11, 'name': '>110 km/h', 'start': 111, 'end': 255},
        ])
        self.assertEqual(response.data["speed_metric"], "km/h")
        self.assertEqual(response.data["vehicle_groups"], {})

    def test_can_change_configuration(self):
        """
        Test that a user can change his configuration
        """
        self.client.force_authenticate(self.user)
        response = self.client.change_configuration(
            day_times={
                "morning": ["06:00", "11:00"],
                "afternoon": ["11:00", "15:00"],
                "evening": ["15:00", "18:00"],
                "night": ["18:00", "05:00"],
            },
            speed_intervals=[
                {"name": "50", "start": 51, "end": 60},
                {"name": "60", "start": 61, "end": 70},
            ],
            percentiles=[5, 95],
            vehicle_groups={
                MeasuringObjectVehicleClass.VEHICLE_GROUP_1: {
                    "name": "Heavy",
                    "classes": [
                        MeasuringObjectVehicleClass.BUS,
                        MeasuringObjectVehicleClass.SEMI_TRAILER_TRUCK,
                        MeasuringObjectVehicleClass.TRUCK,
                        MeasuringObjectVehicleClass.TRUCK_W_TRAILER,
                    ],
                },
                MeasuringObjectVehicleClass.VEHICLE_GROUP_2: {
                    "name": "Light",
                    "classes": [
                        MeasuringObjectVehicleClass.BICYCLE,
                        MeasuringObjectVehicleClass.MOTORBIKE,
                    ],
                },
                MeasuringObjectVehicleClass.VEHICLE_GROUP_3: {
                    "name": "Medium",
                    "classes": [
                        MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW,
                        MeasuringObjectVehicleClass.CAR,
                        MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW,
                        MeasuringObjectVehicleClass.CAR_W_TRAILER,
                    ],
                },
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            set(response.data),
            {
                "url",
                "user",
                "day_times",
                "percentiles",
                "speed_intervals",
                "speed_metric",
                "vehicle_groups",
            },
        )
        self.assertEqual(
            response.data["url"],
            response.wsgi_request.build_absolute_uri(
                reverse("v1:configurations:configuration-detail")
            ),
        )
        self.assertEqual(
            response.data["user"],
            response.wsgi_request.build_absolute_uri(
                reverse("v1:accounts:user-detail", kwargs={"pk": self.user.pk})
            ),
        )
        self.assertEqual(
            response.data["day_times"],
            {
                "morning": ["06:00:00", "11:00:00"],
                "afternoon": [
                    "11:00:00",
                    "15:00:00",
                ],
                "evening": [
                    "15:00:00",
                    "18:00:00",
                ],
                "night": [
                    "18:00:00",
                    "05:00:00",
                ],
            },
        )
        self.assertEqual(response.data["percentiles"], [5, 95])
        self.assertEqual(
            response.data["speed_intervals"],
            [
                {"order": 1, "name": "50", "start": 51, "end": 60},
                {"order": 2, "name": "60", "start": 61, "end": 70},
            ],
        )
        self.assertEqual(response.data["speed_metric"], "km/h")

        config = Configuration.objects.get(user=self.user)
        self.assertEqual(
            config.day_times_morning,
            [
                datetime.time(6),
                datetime.time(11),
            ],
        )
        self.assertEqual(
            config.day_times_afternoon,
            [
                datetime.time(11),
                datetime.time(15),
            ],
        )
        self.assertEqual(
            config.day_times_evening,
            [
                datetime.time(15),
                datetime.time(18),
            ],
        )
        self.assertEqual(
            config.day_times_night,
            [
                datetime.time(18),
                datetime.time(5),
            ],
        )
        self.assertEqual(config.percentiles, [5, 95])
        self.assertEqual(config.speed_intervals_dict, {"50": [51, 60], "60": [61, 70]})
        self.assertEqual(config.speed_metric, "km/h")

        self.assertEqual(
            config.vehicle_groups,
            {
                MeasuringObjectVehicleClass.VEHICLE_GROUP_1: VehicleGroup(
                    "Heavy",
                    [
                        MeasuringObjectVehicleClass.BUS,
                        MeasuringObjectVehicleClass.SEMI_TRAILER_TRUCK,
                        MeasuringObjectVehicleClass.TRUCK,
                        MeasuringObjectVehicleClass.TRUCK_W_TRAILER,
                    ],
                ),
                MeasuringObjectVehicleClass.VEHICLE_GROUP_2: VehicleGroup(
                    "Light",
                    [
                        MeasuringObjectVehicleClass.BICYCLE,
                        MeasuringObjectVehicleClass.MOTORBIKE,
                    ],
                ),
                MeasuringObjectVehicleClass.VEHICLE_GROUP_3: VehicleGroup(
                    "Medium",
                    [
                        MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW,
                        MeasuringObjectVehicleClass.CAR,
                        MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW,
                        MeasuringObjectVehicleClass.CAR_W_TRAILER,
                    ],
                ),
            },
        )

    def test_change_configuration_speed_intervals_validate_start_required(self):
        self.client.force_authenticate(self.user)
        response = self.client.change_configuration(
            speed_intervals=[
                {'name': '1', 'end': 100},
            ],
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertEqual(response.data['speed_intervals'][0]['start'][0]['code'], 'required')

    def test_change_configuration_speed_intervals_validate_end_required(self):
        self.client.force_authenticate(self.user)
        response = self.client.change_configuration(
            speed_intervals=[
                {'name': '1', 'start': 1},
            ],
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertEqual(response.data['speed_intervals'][0]['end'][0]['code'], 'required')

    def test_change_configuration_speed_intervals_validate_name_required(self):
        self.client.force_authenticate(self.user)
        response = self.client.change_configuration(
            speed_intervals=[
                {'start': 1, 'end': 100},
            ],
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertEqual(response.data['speed_intervals'][0]['name'][0]['code'], 'required')

    def test_change_configuration_speed_intervals_validate_start_gt_end(self):
        self.client.force_authenticate(self.user)
        response = self.client.change_configuration(
            speed_intervals=[
                {'name': 'valid_start_lte_end', 'start': 100, 'end': 100},
                {'name': 'invalid_start_gt_end', 'start': 101, 'end': 100},
            ],
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertEqual(response.data['speed_intervals'][1]['non_field_errors'][0]['code'], 'start_gt_end')

    def test_change_configuration_vehicle_groups_validate_invalid_keys(self):
        self.client.force_authenticate(self.user)
        response = self.client.change_configuration(
            vehicle_groups={
                MeasuringObjectVehicleClass.VEHICLE_GROUP_1: {
                    "name": "Heavy",
                    "classes": [
                        MeasuringObjectVehicleClass.BUS,
                        MeasuringObjectVehicleClass.SEMI_TRAILER_TRUCK,
                        MeasuringObjectVehicleClass.TRUCK,
                        MeasuringObjectVehicleClass.TRUCK_W_TRAILER,
                    ],
                },
                "No valid vehicle group id": {
                    "name": "Light",
                    "classes": [
                        MeasuringObjectVehicleClass.BICYCLE,
                        MeasuringObjectVehicleClass.MOTORBIKE,
                    ],
                },
            },
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertEqual(response.data['vehicle_groups'][0]['code'], 'invalid_keys')

        response = self.client.change_configuration(
            vehicle_groups={
                MeasuringObjectVehicleClass.CAR: {
                    "name": "Heavy",
                    "classes": [
                        MeasuringObjectVehicleClass.BUS,
                    ],
                },
            },
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertEqual(response.data['vehicle_groups'][0]['code'], 'invalid_keys')

    def test_can_not_delete_configuration(self):
        """
        Test that a user can not delete his configuration
        """
        self.client.force_authenticate(self.user)
        url = reverse('v1:configurations:configuration-detail')
        response = self.client.delete(url, format='json')
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
