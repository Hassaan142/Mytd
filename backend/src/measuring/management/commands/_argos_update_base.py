from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from measuring.models import ArgosMeasurement


class UpdateArgosMeasurementBaseCommand(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("measurement_id", type=int, help="ARGOS measurement id")
        parser.add_argument("--user-id", type=int, required=True)
        parser.add_argument(
            "--force-old-counting",
            type=int,
            nargs='?',
            const=1,
            default=0,
            help="Force the usage of the old counting method.",
        )

    def _get_measurement(self, options):
        try:
            measurement = ArgosMeasurement.objects.get(id=options["measurement_id"])
        except ArgosMeasurement.DoesNotExist:
            raise CommandError(
                f"Argos measurement with ID {options['measurement_id']} does not exist"
            )
        return measurement

    def _get_force_old_counting(self, options):
        return bool(int(options["force_old_counting"]))
