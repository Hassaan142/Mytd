# -*- coding: utf-8 -*-
from __future__ import annotations

import os

from django.test.utils import override_settings

from measuring.jobs import CeleryTaskArgosImportAndCountJobController
from measuring.management.commands._argos_import_base import ImportArgosBaseCommand


class Command(ImportArgosBaseCommand):
    def handle(self, *args, **options):
        argos_tusd_file = options["tusd_file"]
        user_id = options["user_id"]
        measuring_site_id = options.get("measuring_site_id", None)
        device_id = options.get("device_id", None)
        timelines = self.get_timelines(options)
        merge_with_argos_tusd_file = options.get("merge_with", None)
        import_tracks = bool(options.get("import_tracks", 0))

        with override_settings(CELERY_TASK_ALWAYS_EAGER=True):
            task_id = CeleryTaskArgosImportAndCountJobController.submit_import_job(
                argos_tusd_file,
                user_id=user_id,
                measuring_site_id=measuring_site_id,
                device_id=device_id,
                timelines=timelines,
                merge_with_argos_tusd_file=merge_with_argos_tusd_file,
                import_tracks=import_tracks,
                task_id=os.getenv("AWS_BATCH_JOB_ID"),
            )

        self.stdout.write(
            self.style.SUCCESS(
                (
                    f"Successfully imported {argos_tusd_file}"
                    if not merge_with_argos_tusd_file
                    else (
                        f"Successfully merged {argos_tusd_file} and"
                        f" {merge_with_argos_tusd_file}"
                    )
                )
            )
            + f" (Task ID: {task_id})."
        )
