from __future__ import annotations

import typing
from django.db import migrations
from packaging import version

from utils.general import select_latest_version

if typing.TYPE_CHECKING:
    from measuring.models import ArgosInstrumentStatus, ArgosMeasurementUpload


def populate_new_fields(apps, schema_editor):
    ArgosInstrumentStatusModel: typing.Type[ArgosInstrumentStatus] = apps.get_model(
        "measuring", "ArgosInstrumentStatus"
    )
    ArgosMeasurementUploadModel: typing.Type[ArgosMeasurementUpload] = apps.get_model(
        "measuring", "ArgosMeasurementUpload"
    )

    for _status in ArgosInstrumentStatusModel.objects.all():
        status: ArgosInstrumentStatus = _status
        version_dicts = status.measuring_instrument.argos_uploads.all().values(
            "ui_version",
            "detector_version",
            "tracking_version",
            "counting_version_on_upload",
        )

        if not version_dicts:
            continue

        ui_version = select_latest_version(
            *[version_dict["ui_version"] for version_dict in version_dicts]
        )
        detector_version = select_latest_version(
            *[version_dict["detector_version"] for version_dict in version_dicts]
        )
        tracking_version = select_latest_version(
            *[version_dict["tracking_version"] for version_dict in version_dicts]
        )
        counting_version = select_latest_version(
            *[
                version_dict["counting_version_on_upload"]
                for version_dict in version_dicts
            ]
        )

        if ui_version:
            measuring_instrument = status.measuring_instrument
            measuring_instrument.version = select_latest_version(
                ui_version, measuring_instrument.version
            )
            measuring_instrument.save(update_fields=["version"])

        status_update_fields = []
        if detector_version:
            status.detector_version = select_latest_version(
                status.detector_version, detector_version
            )
            status_update_fields.append("detector_version")
        if tracking_version:
            status.tracking_version = select_latest_version(
                status.tracking_version, tracking_version
            )
            status_update_fields.append("tracking_version")
        if counting_version:
            status.counting_version = select_latest_version(
                status.counting_version, counting_version
            )
            status_update_fields.append("counting_version")
        status.save(update_fields=status_update_fields)


class Migration(migrations.Migration):
    dependencies = [
        ("measuring", "0099_argosinstrumentstatus_counting_version_and_more"),
    ]

    operations = [
        migrations.RunPython(
            code=populate_new_fields, reverse_code=migrations.RunPython.noop
        ),
    ]
