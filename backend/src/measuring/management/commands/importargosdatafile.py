# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import argparse
import datetime
import os

from django.core.files import File
from django.core.management import CommandError
from django.utils.dateparse import parse_datetime

from measuring.importing.base import ParserError
from measuring.management.commands._import_base import ImportMeasurementCommand
from measuring.exceptions import MeasurementUploadAlreadyExistsException


class Command(ImportMeasurementCommand):
    help = 'Import raw ARGOS csv/txt file.'

    def add_arguments(self, parser):
        super().add_arguments(parser)

        # mandatory
        parser.add_argument(
            '-f', '--file',
            dest='file',
            required=True,
            type=argparse.FileType('rb'),
            help='Path to ARGOS data file.',
        )

        parser.add_argument(
            '--start',
            default=datetime.datetime.utcnow().isoformat(),
            type=parse_datetime,
            help='ISO formatted start date.',
        )

        # TODO: add --distances argument

    def create_data_set(
            self, measurement, directions, measuring_instrument,
            snapshot, *args, **options):

        f = File(options['file'], name=os.path.basename(options['file'].name))

        try:
            return measurement.import_data_set_from_data_file(
                f,
                measurement_time=options['start'],
                directions=directions,
                measuring_instrument=measuring_instrument,
                snapshot_f=snapshot
            )
        except ParserError as exc:
            raise CommandError(exc)
        except MeasurementUploadAlreadyExistsException as exc:
            raise CommandError(exc)
        finally:
            f.close()
