from django.core.management.base import BaseCommand
from django.db.models import Max

from system.models import Patch


class Command(BaseCommand):
    help = "Allocate a Patch to all relevant measuring instruments. Creates patch if not exists."

    def add_arguments(self, parser):
        parser.add_argument(
            "--level", type=int, nargs="?", help="Level of the patch (optional)"
        )
        parser.add_argument("instrument_type", type=str, help="Type of instrument")
        parser.add_argument("version_expr", type=str, help="Version expression")
        parser.add_argument("description", type=str, help="Description of the patch")

    def handle(self, *args, **options):
        level = options.get("level")
        instrument_type = options["instrument_type"]
        version_expr = options["version_expr"]
        description = options["description"]

        if not level:
            level = Patch.objects.aggregate(Max("level"))["level__max"] + 1

        patch, created = Patch.objects.get_or_create(
            level=level,
            instrument_type=instrument_type,
            defaults={
                "description": description,
                "version_expr": version_expr,
            },
        )

        if created:
            self.stdout.write(
                self.style.SUCCESS('Successfully created Patch "%s"' % patch.id)
            )
        else:
            self.stdout.write(
                self.style.SUCCESS('Found existing Patch "%s"' % patch.id)
            )

        instrument_patches = patch.allocate()
        self.stdout.write(
            self.style.SUCCESS(
                "Successfully allocated Patch to %d instruments"
                % len(instrument_patches)
            )
        )
