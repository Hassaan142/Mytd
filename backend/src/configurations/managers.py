from django.db import models


_DEFAULT_SPEED_INTERVALS = [
    {'name': '10 km/h', 'start': 0, 'end': 10, 'order': 0},
    {'name': '20 km/h', 'start': 11, 'end': 20, 'order': 1},
    {'name': '30 km/h', 'start': 21, 'end': 30, 'order': 2},
    {'name': '40 km/h', 'start': 31, 'end': 40, 'order': 3},
    {'name': '50 km/h', 'start': 41, 'end': 50, 'order': 4},
    {'name': '60 km/h', 'start': 51, 'end': 60, 'order': 5},
    {'name': '70 km/h', 'start': 61, 'end': 70, 'order': 6},
    {'name': '80 km/h', 'start': 71, 'end': 80, 'order': 7},
    {'name': '90 km/h', 'start': 81, 'end': 90, 'order': 8},
    {'name': '100 km/h', 'start': 91, 'end': 100, 'order': 9},
    {'name': '110 km/h', 'start': 101, 'end': 110, 'order': 10},
    {'name': '>110 km/h', 'start': 111, 'end': 255, 'order': 11},
]


class ConfigurationManager(models.Manager):

    def create(self, *args, **kwargs):
        configuration = super().create(*args, **kwargs)
        configuration.create_speed_intervals(_DEFAULT_SPEED_INTERVALS)
        return configuration
