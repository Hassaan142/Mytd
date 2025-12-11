# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from django.utils.dateparse import parse_time

from measuring.utils.datastructures import MeasuringObjectVehicleClass
from measuring.management.commands._import_base import ImportMeasurementCommand
from utils.argparse import MappingType
from utils.django.utils.dateparse import parse_datetime_aware


class Command(ImportMeasurementCommand):
    # TODO: Only working for ArgosMeasurement. (Currently there are not other Measurement types anyway.)
    help = 'Generate measuring site with random data'

    def add_arguments(self, parser):
        super().add_arguments(parser)

        # mandatory parameter start
        parser.add_argument(
            '-b', '--start',
            required=True,
            type=parse_datetime_aware,
            help='ISO formatted start date.',
        )

        # mandatory parameter end
        parser.add_argument(
            '-e', '--end',
            required=True,
            type=parse_datetime_aware,
            help='ISO formatted end date.',
        )

        # mandatory parameter instrument type
        parser.add_argument(
            '-i', '--instrument-type',
            required=True,
            choices=['argos'],
            help='Type of measurement instrument, e.g. `ARGOS`'
        )

        # optional parameters
        parser.add_argument(
            '--speed-mu',
            type=int,
            help='Speed mean.'
        )

        parser.add_argument(
            '--speed-sigma',
            type=int,
            help='Speed standard deviation.'
        )

        parser.add_argument(
            '--time-frame-start',
            type=parse_time,
            help='Time frame start time.'
        )

        parser.add_argument(
            '--time-frame-end',
            type=parse_time,
            help='Time frame end time.'
        )

        parser.add_argument(
            '--vehicle-classes',
            type=MappingType(item_type=(MeasuringObjectVehicleClass, int)),
            nargs='+',
            metavar='CAR|BICYCLE|MOTORBIKE|TRUCK|BUS|TRANSPORTER_W_WINDOW|...=WEIGHT',
            help='Vehicle class and weight, e.g. `CAR=80 BICYCLE=5 TRUCK=5 BUS=10`.',
        )

        parser.add_argument(
            '--qualifiers',
            type=MappingType(item_type=(int, int)),
            nargs='+',
            metavar='NAME=WEIGHT',
            help='Qualifier and weight, e.g. `100=80 75=10 50=10`.',
        )

    def create_data_set(
            self, measurement, directions, measuring_instrument,
            snapshot, *args, **options):

        time_frame = None if not options['time_frame_start'] and not options['time_frame_end'] else (
            options['time_frame_start'], options['time_frame_end'],
        )
        vehicle_classes, vehicle_class_weights = (None, None) if \
            options['vehicle_classes'] is None else zip(*options['vehicle_classes'])
        qualifiers, qualifier_weights = (None, None) if \
            options['qualifiers'] is None else zip(*options['qualifiers'])

        return measurement.create_data_set_from_random_data(
            options['start'], options['end'],
            directions=directions,
            measuring_instrument=measuring_instrument,
            snapshot_f=snapshot,
            speed_mu=options['speed_mu'],
            speed_sigma=options['speed_sigma'],
            vehicle_classes=vehicle_classes,
            vehicle_class_weights=vehicle_class_weights,
            qualifiers=qualifiers,
            qualifier_weights=qualifier_weights,
            time_frame=time_frame,
            microseconds=True
        )
