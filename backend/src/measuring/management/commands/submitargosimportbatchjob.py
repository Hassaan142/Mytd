# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

from django.core.management import CommandError

from measuring.jobs import (
    AwsBatchArgosImportAndCountJobController,
    BaseArgosImportAndCountJobControllerException,
)
from measuring.management.commands._argos_import_base import ImportArgosBaseCommand


class Command(ImportArgosBaseCommand):
    def handle(self, *args, **options):
        argos_tusd_file = options["tusd_file"]
        merge_with_argos_tusd_file = options.get("merge_with", None)
        user_id = options["user_id"]
        measuring_site_id = options.get("measuring_site_id", None)
        device_id = options.get("device_id", None)
        timelines = self.get_timelines(options)
        import_tracks = bool(options.get("import_tracks", 0))

        try:
            job_id = AwsBatchArgosImportAndCountJobController.submit_import_job(
                argos_tusd_file,
                user_id=user_id,
                measuring_site_id=measuring_site_id,
                device_id=device_id,
                timelines=timelines,
                merge_with_argos_tusd_file=merge_with_argos_tusd_file,
                import_tracks=import_tracks,
            )
        except BaseArgosImportAndCountJobControllerException as exc:
            raise CommandError(str(exc))

        self.stdout.write(self.style.SUCCESS(f"Successfully submitted job {job_id}."))
