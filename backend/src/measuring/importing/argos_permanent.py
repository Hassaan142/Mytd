import base64
import datetime
import enum
import io
import json
import logging
import typing

from django.conf import settings
from django.core.files import File
from django.core.files.images import ImageFile
from django.db import transaction
from track_counting.settings import DEFAULT_CAMERA_PITCH_ANGLE

from argos_kinesis_output_consumer.exceptions import (
    RecordProcessorConfigurationMissingException,
)
from measuring.data.models import ArgosMeasurementObject
from measuring.importing import argos
from measuring.models import (
    ArgosMeasurement,
    ArgosMeasurementDataSet,
    ArgosMeasurementUpload,
    FailedMeasurementRecord,
    MeasuringInstrument,
)
from measuring.tasks import merge_raw_s3_blocks_to_rdp_file
from measuring.utils.datastructures import (
    ArgosCountingMeta,
    ArgosPermanentImportProcessingStage,
    KinesisDataEntry,
)

logger = logging.getLogger(settings.AKC_LOGGER_NAME)


# TODO: Eventually create a new Data Source and put all this logic in there


# Copy of
# aws/stacks/assets/argos_permanent/helpers.lambda_utils.datastructures.OutputDataTypes
class OutputDataTypes(enum.Enum):
    CONFIGURATION = "configuration"
    SNAPSHOT = "snapshot"
    MEASUREMENT_END_MARKER = "measurement_end_marker"
    HEARTBEAT = "heartbeat"
    RESULT_ROW = "result_row"


def _get_counting_config(
    data_entries: typing.List[KinesisDataEntry],
) -> typing.Tuple[argos.ArgosTrackCountingConfig, ArgosCountingMeta]:
    config_entry = [
        entry
        for entry in data_entries
        if entry.data_type == OutputDataTypes.CONFIGURATION.value
    ]
    if not config_entry:
        raise RecordProcessorConfigurationMissingException(
            "No configuration found in batch. Configuration must be present in the"
            " stream before data events."
        )
    config_entry = config_entry[0].data

    counting_data: dict = (
        config_entry if isinstance(config_entry, dict) else json.loads(config_entry)
    )

    counting_config_dict = counting_data.get("config")
    counting_meta_dict: dict = counting_data.get("meta")

    pedestrian_polygons = []
    for polygon_name, polygon in counting_config_dict.get(
        "pedestrian_polygons", []
    ).items():
        port_lines = []
        character = 65
        for line in polygon["lines"]:
            line["name"] = f"{polygon_name}{chr(character)}"
            character += 1
            port_lines.append(line)
        pedestrian_polygons.append(
            {"name": polygon_name, "type": "pedestrians", "port_lines": port_lines}
        )

    counting_config_kwargs = {
        "lines": counting_config_dict["lines"],
        # Speed measurements are currently not handled in the new RDP system
        "distances": [],
        "measurement_type": argos.ArgosMeasurementType(
            counting_config_dict["measurement_type"]
        ),
        "fps": counting_meta_dict["fps"],
        "polygon_mode": counting_meta_dict["polygon_mode"],
        "pitch_angle": counting_meta_dict["pitch_angle"] or DEFAULT_CAMERA_PITCH_ANGLE,
        "pd_polygons": pedestrian_polygons,
        "country": counting_config_dict["country"],
        "argos_ui_version": counting_meta_dict.get("argos_ui_version"),
        "detector_version": counting_meta_dict.get("detector_version"),
        "tracking_version": counting_meta_dict["tracking_version"],
        "counting_version": counting_meta_dict.get("counting_version"),
    }

    # Create counting meta info
    measurement_start_time = counting_meta_dict["measurement_start_time"]
    measurement_end_time = counting_meta_dict["measurement_end_time"]
    if measurement_start_time:
        counting_meta_dict["measurement_start_time"] = datetime.datetime.fromisoformat(
            measurement_start_time
        )
    if measurement_end_time:
        counting_meta_dict["measurement_end_time"] = datetime.datetime.fromisoformat(
            measurement_end_time
        )

    # noinspection PyArgumentList
    return (
        argos.ArgosTrackCountingConfig(**counting_config_kwargs),
        ArgosCountingMeta(**counting_meta_dict),
    )


def _load_snapshot_file(data_entry: KinesisDataEntry):
    file = io.BytesIO(base64.b64decode(data_entry.data))
    file.seek(0)
    return ImageFile(file, "snapshot.jpg")


def _get_snapshot(data_entries: typing.List[KinesisDataEntry]):
    snapshot = [
        entry
        for entry in data_entries
        if entry.data_type == OutputDataTypes.SNAPSHOT.value
    ]
    if not snapshot:
        logger.warning("Snapshot was not found in current batch.")
        return None
    return _load_snapshot_file(snapshot[0])


@transaction.atomic
def setup_measurement(
    argos_measurement: ArgosMeasurement,
    instrument: MeasuringInstrument,
    data_entries: typing.List[KinesisDataEntry],
    data_set_uuid: str,
):
    counting_config, counting_meta = _get_counting_config(data_entries)
    config_f = io.BytesIO(counting_config.to_xml().encode())

    snapshot_f = _get_snapshot(data_entries=data_entries)

    # Data start and Data end is handled when records are inserted
    data_set = argos_measurement.create_data_set(
        measuring_instrument=instrument,
        uuid=data_set_uuid,
        snapshot_f=snapshot_f,
        data_is_speed_measured=counting_config.measurement_type
        == argos.ArgosMeasurementType.SPEED,
        data_status=ArgosMeasurementDataSet.DATA_STATUS_IN_PROGRESS,
        instrument_config_pitch_angle=counting_config.pitch_angle,
        polygons=counting_config.pd_polygons,
        port_lines=counting_config.lines,
        distances=counting_config.speed_distances,
        directions_valid=False,
        data_source_type=ArgosMeasurementUpload.DATA_SOURCE_TYPE,
        data_start=counting_meta.measurement_start_time,
        data_end=counting_meta.measurement_end_time,
        is_streamed=True,
        is_endless=not counting_meta.measurement_end_time,
    )

    upload = ArgosMeasurementUpload.objects.create(
        data_set=data_set.argos,
        creator=argos_measurement.creator,
        measuring_instrument=instrument,
        configuration_file=File(
            config_f, argos.ArgosMeasurementFile.CONFIGURATION_FILE_NAME
        ),
        counting_results_dir=counting_meta.s3_files_dir,
        ui_version=counting_config.argos_ui_version,
        detector_version=counting_config.detector_version,
        tracking_version=counting_config.tracking_version,
        counting_version=counting_config.counting_version,
        counting_version_on_upload=counting_config.counting_version,
        configuration_parsed=counting_config,
        measurement_time=counting_meta.measurement_start_time,
    )
    instrument.update_version(upload.ui_version)

    if not data_set.directions:
        data_set.update_directions_from_port_lines()
    if data_set.polygons and not data_set.directions_pedestrians_cls:
        data_set.update_pedestrian_polygons_directions_from_polygons()

    argos_measurement.set_missing_direction_names_from_port_lines_using_dataset(
        data_set=data_set
    )

    return data_set


def _create_measurement(
    object_entries: typing.List[KinesisDataEntry],
    data_set_uuid: str,
    device_id: str,
) -> typing.Optional[ArgosMeasurementDataSet]:
    # TODO: For merge measurements, only create new dataset (measurement stays the same)
    instrument = MeasuringInstrument.objects.get(serial=device_id)
    argos_measurement = ArgosMeasurement(
        measuring_site=None,
        creator_id=instrument.owner.organization_admin_user_id,
    )

    return setup_measurement(
        argos_measurement=argos_measurement,
        instrument=instrument,
        data_entries=object_entries,
        data_set_uuid=data_set_uuid,
    )


def _process_measurement_records(
    data_set_uuid: str, object_entries: typing.List[KinesisDataEntry]
):
    device_id = object_entries[0].device_id
    measurement_exists = ArgosMeasurementDataSet.objects.filter(
        uuid=data_set_uuid
    ).exists()

    logger.info(
        f"Measurement `{data_set_uuid}` ({device_id}) found"
        if measurement_exists
        else f"Measurement `{data_set_uuid}` ({device_id}) not found. Creating new."
    )

    try:
        data_set = (
            _create_measurement(
                object_entries=object_entries,
                data_set_uuid=data_set_uuid,
                device_id=device_id,
            )
            if not measurement_exists
            # Potentially always unique
            else ArgosMeasurementDataSet.objects.get(uuid=data_set_uuid)
        )
    except Exception as exc:
        logger.exception(exc)

        # Fail this measurement at this point
        FailedMeasurementRecord.objects.create(
            exc_type=type(exc).__name__,
            exc_message=str(exc),
            object_entries=object_entries,
            import_stage=ArgosPermanentImportProcessingStage.CREATE_MEASUREMENT,
        )
        return

    record_data = []
    end_marker_received = False
    heartbeat_time = None

    for entry in object_entries:
        try:
            if (
                entry.data_type == OutputDataTypes.SNAPSHOT.value
                and not data_set.snapshot
            ):
                # In case snapshot was not found in the first batch
                # (Unlikely but just a redundant measure)
                snapshot_f = _load_snapshot_file(entry)
                data_set.snapshot = snapshot_f
                data_set.save(update_fields=["snapshot"])
                data_set.argos_measurement.adopt_snapshot_from_data_set(data_set)
            if entry.data_type == OutputDataTypes.MEASUREMENT_END_MARKER.value:
                logger.info(f"Measurement `{data_set_uuid}` end marker received.")
                merge_raw_s3_blocks_to_rdp_file.delay(data_set_uuid)
                end_marker_received = True
            if entry.data_type == OutputDataTypes.HEARTBEAT.value:
                heartbeat_time = datetime.datetime.fromisoformat(entry.data["time"])
            if entry.data_type != OutputDataTypes.RESULT_ROW.value:
                continue
            # TODO: Write the row to a temporary directory and file maybe? Later add it
            #  to track_counting_info.txt
            raw_record = entry.get_result_row_as_dict(data_set.data_start)
            if not raw_record:
                continue
            record_data.append({"raw": raw_record, "entry": entry})
        except Exception as exc:
            logger.exception(exc)

            FailedMeasurementRecord.objects.create(
                exc_type=type(exc).__name__,
                exc_message=str(exc),
                object_entries=[entry],
                import_stage=ArgosPermanentImportProcessingStage.PRE_PROCESS_RECORDS,
            )

    # Create ArgosMeasurementObjects kwargs
    record_data, _ = data_set.compile_records_from_raw(record_data)

    for record in record_data:
        if "argos_measurement_object_kwargs" not in record:
            continue
        try:
            measurement_object = ArgosMeasurementObject(
                **record["argos_measurement_object_kwargs"], data_set=data_set
            )
            measurement_object.full_clean(validate_unique=False)

            record["argos_measurement_object"] = measurement_object
        except Exception as exc:
            logger.exception(exc)

            FailedMeasurementRecord.objects.create(
                exc_type=type(exc).__name__,
                exc_message=str(exc),
                object_entries=[record["entry"]],
                import_stage=ArgosPermanentImportProcessingStage.CLEAN_MEASUREMENT_OBJECTS,
            )

    logger.info(
        "Sending data to be created: {}".format(
            len(
                [
                    record
                    for record in record_data
                    if "argos_measurement_object" in record
                ]
            )
        )
    )
    data_set.add_raw_records(
        record_data=record_data,
        first_record_present=not measurement_exists,
        end_marker_received=end_marker_received,
        heartbeat_time=heartbeat_time,
    )


def _process_records(
    tracking_object_entries: typing.Dict[str, typing.List[KinesisDataEntry]],
):
    for data_set_uuid, object_entries in tracking_object_entries.items():
        logger.info(
            f"Processing measurement: {data_set_uuid} ({len(object_entries)} entries)"
        )
        try:
            _process_measurement_records(
                data_set_uuid=data_set_uuid,
                object_entries=object_entries,
            )
        except Exception as exc:
            logger.exception(exc)

            # No need to fail this function now. This level of exception
            # should not happen.
            FailedMeasurementRecord.objects.create(
                exc_type=type(exc).__name__,
                exc_message=str(exc),
                object_entries=object_entries,
                import_stage=ArgosPermanentImportProcessingStage.UNKNOWN,
            )


def import_streamed_counting_results(
    data: typing.Dict[str, typing.List[KinesisDataEntry]],
):
    """
    :param data: dict containing data grouped by measurement UUID
    :param logger: Logger for kinesis consumer
    """
    logger.info(f"Received data for {len(data.keys())} measurements in batch.")
    [
        logger.info(f"Measurement dataset {data_set_uuid}: {len(records)} records")
        for data_set_uuid, records in data.items()
    ]
    _process_records(tracking_object_entries=data)
