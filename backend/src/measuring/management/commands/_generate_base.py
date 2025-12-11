# -*- coding: utf-8 -*-

import datetime
from abc import abstractmethod, ABCMeta

from django.core.management import BaseCommand
from django.utils import timezone
from django.utils.dateparse import parse_time

from utils.argparse import MappingType
from utils.django.utils.dateparse import parse_datetime_aware


class GenerateBaseCommand(BaseCommand, metaclass=ABCMeta):

    @abstractmethod
    def handle_data_generation(
            self, start, end, distance, adt, amount, speed_mu, speed_sigma, vehicle_classes,
            vehicle_class_weights, time_frame, directions, qualifiers, qualifier_weights,
            *args, **options
    ):
        """ handle measurement import """

    def handle(self, *args, **options):
        time_frame_start, time_frame_end = options.pop('time_frame_start'), options.pop('time_frame_end')
        time_frame = None if not time_frame_start and not time_frame_end else (
            time_frame_start, time_frame_end,
        )
        vehicle_classes, vehicle_class_weights = (None, None) if \
            options.get('vehicle_classes') is None else zip(*options.pop('vehicle_classes'))
        qualifiers, qualifier_weights = (None, None) if \
            options.get('qualifiers') is None else zip(*options.pop('qualifiers'))

        self.handle_data_generation(
            options.pop('start'), options.pop('end'), distance=options.pop('distance'), adt=options.pop('adt'),
            amount=options.pop('amount'), speed_mu=options.pop('speed_mu'), speed_sigma=options.pop('speed_sigma'),
            vehicle_classes=vehicle_classes, vehicle_class_weights=vehicle_class_weights,
            time_frame=time_frame, directions=options.pop('directions'),
            qualifiers=qualifiers, qualifier_weights=qualifier_weights, **options
        )

    def add_arguments(self, parser):
        parser.add_argument(
            '-s', '--start',
            default=(timezone.now() - datetime.timedelta(days=3)).isoformat(),
            type=parse_datetime_aware,
            help='ISO formatted start date.',
        )

        # mandatory parameter end
        parser.add_argument(
            '-e', '--end',
            default=timezone.now().isoformat(),
            type=parse_datetime_aware,
            help='ISO formatted end date.',
        )

        # optional parameters
        adt_or_amount_group = parser.add_mutually_exclusive_group()
        adt_or_amount_group.add_argument(
            '--adt',
            type=int,
            help='Average daily traffic.'
        )

        adt_or_amount_group.add_argument(
            '--amount',
            type=int,
            help='Amount.'
        )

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
            '--directions',
            nargs='+',
            default=(
                'Alfa',
                'Bravo',
                'Charlie',
                'Delta',
                'Echo',
                'Foxtrot',
                'Golf',
                'Hotel'
            ),
            help='Direction names.'
        )

        parser.add_argument(
            '--distance',
            type=int,
            default=10,
            help='Distance between each direction for speed calculation.'
        )

        parser.add_argument(
            '--vehicle-classes',
            type=MappingType(item_type=(str, int)),
            nargs='+',
            metavar='NAME=WEIGHT',
            help='Vehicle class and weight, e.g. `CAR=80 BICYCLE=5 TRUCK=5 BUS=10`.',
        )

        parser.add_argument(
            '--qualifiers',
            type=MappingType(item_type=(int, int)),
            nargs='+',
            metavar='NAME=WEIGHT',
            help='Qualifier and weight, e.g. `100=80 75=10 50=10`.',
        )