# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from django.core.management import CommandError

from measuring.jobs import (
    AwsBatchArgosImportAndCountJobController,
    BaseArgosImportAndCountJobControllerException,
)
from measuring.management.commands._argos_update_base import UpdateArgosMeasurementBaseCommand


class Command(UpdateArgosMeasurementBaseCommand):
    def handle(self, *args, **options):
        measurement = self._get_measurement(options)
        try:
            job_id = AwsBatchArgosImportAndCountJobController.submit_update_job(
                measurement,
                user_id=options["user_id"],
                force_old_counting=self._get_force_old_counting(options)
            )
        except BaseArgosImportAndCountJobControllerException as exc:
            raise CommandError(str(exc))

        self.stdout.write(self.style.SUCCESS(f"Successfully submitted job {job_id}."))
