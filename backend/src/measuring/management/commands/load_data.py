import os
import warnings

from django.core import serializers
from django.core.management.base import CommandError
from django.core.management.color import no_style
from django.core.management.commands.loaddata import Command as LoadDataCommand
from django.db import DatabaseError, IntegrityError, router

from measuring.data.models import AggDataForTerminatedUploads, ArgosMeasurementObject


class Command(LoadDataCommand):
    help = "Load data from fixtures"

    def reset_sequences(self, connection, models):
        """Reset database sequences for the given connection and models."""
        models = [
            model
            for model in models
            if model._meta.db_table != "data_argosmeasurementobject"
        ]
        sequence_sql = connection.ops.sequence_reset_sql(no_style(), models)
        if sequence_sql:
            if self.verbosity >= 2:
                self.stdout.write("Resetting sequences")
            with connection.cursor() as cursor:
                for line in sequence_sql:
                    cursor.execute(line)

    def save_obj(self, obj):
        if (
            obj.object._meta.app_config in self.excluded_apps
            or type(obj.object) in self.excluded_models
        ):
            return False
        saved = False

        if router.allow_migrate_model(self.using, obj.object.__class__):
            saved = True
            self.models.add(obj.object.__class__)
            try:
                if isinstance(obj.object, ArgosMeasurementObject):
                    obj.object.__dict__.pop("_state", None)
                    kwargs = obj.object.__dict__
                    ArgosMeasurementObject.objects.create(**kwargs)
                else:
                    obj.save(using=self.using)
            # psycopg raises ValueError if data contains NUL chars.
            except (DatabaseError, IntegrityError, ValueError) as e:
                e.args = (
                    "Could not load %(object_label)s(pk=%(pk)s): %(error_msg)s"
                    % {
                        "object_label": obj.object._meta.label,
                        "pk": obj.object.pk,
                        "error_msg": e,
                    },
                )
                raise
        if obj.deferred_fields:
            self.objs_with_deferred_fields.append(obj)

        return saved

    def load_label(self, fixture_label):
        """Load fixtures files for a given label."""
        show_progress = self.verbosity >= 3
        for fixture_file, fixture_dir, fixture_name in self.find_fixtures(
            fixture_label
        ):
            _, ser_fmt, cmp_fmt = self.parse_name(os.path.basename(fixture_file))
            open_method, mode = self.compression_formats[cmp_fmt]
            fixture = open_method(fixture_file, mode)
            self.fixture_count += 1
            objects_in_fixture = 0
            loaded_objects_in_fixture = 0
            if self.verbosity >= 2:
                self.stdout.write(
                    "Installing %s fixture '%s' from %s."
                    % (ser_fmt, fixture_name, humanize(fixture_dir))
                )
            try:
                objects = serializers.deserialize(
                    ser_fmt,
                    fixture,
                    using=self.using,
                    ignorenonexistent=self.ignore,
                    handle_forward_references=True,
                )

                measurement_objs = []
                for obj in objects:
                    objects_in_fixture += 1
                    if self.save_obj(obj):
                        if isinstance(obj.object, ArgosMeasurementObject):
                            measurement_objs.append(obj.object)
                        loaded_objects_in_fixture += 1
                        if show_progress:
                            self.stdout.write(
                                "\rProcessed %i object(s)." % loaded_objects_in_fixture,
                                ending="",
                            )
                AggDataForTerminatedUploads.objects.bulk_create(measurement_objs)
            except Exception as e:
                if not isinstance(e, CommandError):
                    e.args = (
                        "Problem installing fixture '%s': %s" % (fixture_file, e),
                    )
                raise
            finally:
                fixture.close()

            if objects_in_fixture and show_progress:
                self.stdout.write()  # Add a newline after progress indicator.
            self.loaded_object_count += loaded_objects_in_fixture
            self.fixture_object_count += objects_in_fixture
            # Warn if the fixture we loaded contains 0 objects.
            if objects_in_fixture == 0:
                warnings.warn(  # noqa: B028
                    "No fixture data found for '%s'. (File format may be invalid.)"
                    % fixture_name,
                    RuntimeWarning,
                )


def humanize(dirname):
    return "'%s'" % dirname if dirname else "absolute path"
