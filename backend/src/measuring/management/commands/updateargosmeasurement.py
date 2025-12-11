# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import os

from django.test.utils import override_settings

from measuring.management.commands._argos_update_base import UpdateArgosMeasurementBaseCommand
from measuring.jobs import CeleryTaskArgosImportAndCountJobController

class Command(UpdateArgosMeasurementBaseCommand):
    def handle(self, *args, **options):
        measurement = self._get_measurement(options)

        with override_settings(CELERY_TASK_ALWAYS_EAGER=True):
            task_id = CeleryTaskArgosImportAndCountJobController.submit_update_job(
                measurement,
                user_id=options["user_id"],
                force_old_counting=self._get_force_old_counting(options),
                task_id=os.getenv("AWS_BATCH_JOB_ID"),
            )

        self.stdout.write(
            self.style.SUCCESS(f"Successfully updated {measurement} ({measurement.id})")
            + f" (Task ID: {task_id})."
        )
