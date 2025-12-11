# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import json
import os.path

from django.conf import settings
from django.core.management import BaseCommand, CommandError
from django.test import override_settings

from measuring.jobs import CeleryTaskArgosImportAndCountJobController
from measuring.models import MeasuringInstrument, MeasuringSite


class Command(BaseCommand):
    help = (
        "Run a basic test. Useful for debugging a specific logic, "
        "especially importing logic."
    )
    requires_migrations_checks = True

    def add_arguments(self, parser):
        super().add_arguments(parser)
        parser.add_argument(
            "-f",
            type=str,
            help="File name or relative path from dev-doc. (test.argos by default)",
        )

    def handle(self, *args, **options):
        relative_path = options.get("file") or "test.argos"
        filepath = os.path.join(settings.BASE_DIR, "dev-doc", relative_path)
        filename = os.path.basename(filepath)
        base_filename = os.path.splitext(filename)[0]

        if not os.path.exists(filepath):
            raise CommandError(f"File at path {filepath} does not exist.")

        tusd_path = "/var/www/data/media/tusd"
        tusd_filepath = os.path.join(tusd_path, base_filename)
        tusd_info_filepath = os.path.join(tusd_path, f"{base_filename}.info")

        site: MeasuringSite = MeasuringSite.objects.filter().first()
        site.measurements.all().delete()
        instrument = MeasuringInstrument.objects.get(serial="AG0000021")

        file_stats = os.stat(filepath)
        tusd_file_info = {
            "ID": base_filename,
            "Size": file_stats.st_size,
            "SizeIsDeferred": False,
            "Offset": 0,
            "MetaData": {
                "filename": filename,
                "filetype": "application/octet-stream",
                "name": "test.argos",
                "relativePath": "null",
                "type": "application/octet-stream",
            },
            "IsPartial": False,
            "IsFinal": False,
            "PartialUploads": None,
            "Storage": {
                "Path": "/srv/tusd-data/data/test",
                "Type": "filestore",
            },
        }

        with open(filepath, "rb") as in_file, open(
            tusd_filepath, "wb"
        ) as out_file, open(tusd_info_filepath, "w") as info_file:
            out_file.write(in_file.read())
            json.dump(tusd_file_info, info_file)

        with override_settings(CELERY_TASK_ALWAYS_EAGER=True):
            CeleryTaskArgosImportAndCountJobController.submit_import_job(
                tusd_filepath,
                user_id=1,
                measuring_site_id=site.pk,
                device_id=instrument.id,
                timelines=None,
                merge_with_argos_tusd_file=None,
            )
