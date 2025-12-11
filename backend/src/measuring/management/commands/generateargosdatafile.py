# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import argparse
import sys

from measuring.data.random import generate_random_data_file
from measuring.management.commands._generate_base import GenerateBaseCommand


class Command(GenerateBaseCommand):
    help = 'Generate random data in ARGOS txt format'
    requires_migrations_checks = False
    requires_system_checks = []

    def add_arguments(self, parser):
        super().add_arguments(parser)

        parser.add_argument(
            '-o', '--output-file',
            type=argparse.FileType('w'),
            help='Write data to output file.'
        )

    def handle_data_generation(
            self, start, end, distance, adt, amount, speed_mu, speed_sigma, vehicle_classes,
            vehicle_class_weights, time_frame, directions, qualifiers, qualifier_weights,
            *args, **options):
        
        f = options['output_file'] or sys.stdout

        generate_random_data_file(
            f, start, end, distance=distance, adt=adt, amount=amount, speed_mu=speed_mu,
            speed_sigma=speed_sigma, vehicle_classes=vehicle_classes,
            vehicle_class_weights=vehicle_class_weights, time_frame=time_frame,
            directions=directions, qualifiers=qualifiers,
            qualifier_weights=qualifier_weights, microseconds=True
        )

        f.close()

