# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
import os

from django.contrib.auth import get_user_model
from django.core.files import File
from django.core.management import CommandError

from measuring.exceptions import MeasurementUploadAlreadyExistsException
from measuring.importing.base import ParserError
from measuring.management.commands._import_base import ImportMeasurementCommand


class Command(ImportMeasurementCommand):
    help = "Import zip compressed ARGOS measurement file."

    def add_arguments(self, parser):
        super().add_arguments(parser)

        # mandatory
        parser.add_argument(
            "-f",
            "--file",
            dest="file",
            required=True,
            type=argparse.FileType("rb"),
            help="Path to ARGOS measurement file.",
        )

        parser.add_argument(
            "--no-import-tracks",
            dest="import_tracks",
            action="store_false",
            help="Deactivate importing of tracks. By default, tracks will be imported.",
        )

    def create_data_set(
        self, measurement, directions, measuring_instrument, snapshot, *args, **options
    ):

        f = File(options["file"], name=os.path.basename(options["file"].name))
        creator = options.get("creator", None)
        if creator is None:
            User = get_user_model()
            try:
                creator = get_user_model().objects.filter(is_superuser=True).earliest()
            except User.DoesNotExist:
                raise CommandError(
                    "Can not find a superuser. Please provide a `creator` by yourself."
                )

        try:
            return measurement.import_data_set_from_measurement_file(
                f,
                measuring_instrument=measuring_instrument,
                snapshot_f=snapshot,
                directions=directions,
                creator=creator,
                import_tracks=options["import_tracks"],
            )
        except (ParserError, MeasurementUploadAlreadyExistsException) as exc:
            raise CommandError(exc)
        finally:
            f.close()
