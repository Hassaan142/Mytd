# -*- coding: utf-8 -*-
import copy
import datetime
import hashlib
import importlib
import io
import json
import logging
import math
import os.path
import typing
import uuid
from abc import ABC, abstractmethod
from contextlib import ExitStack, contextmanager
from functools import partial

import boto3
from botocore.response import StreamingBody
from celery import shared_task
from django.apps import apps
from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import SuspiciousFileOperation
from django.core.files import File
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.mail import send_mail
from django.db import models, transaction
from django.db.models import Q
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from google.protobuf.json_format import MessageToDict
from rest_framework.exceptions import ValidationError
from track_counting.component.active_tracks import ActiveTracks
from track_counting.component.counting_status import CountingStatus
from track_counting.component.protobuf import events_pb2
from track_counting.exceptions import FileError as TrackCountingFileError
from track_counting.exceptions import InvalidTrackTimeError
from track_counting.track_counting import process_src_file
from user_tasks.models import UserTaskArtifact, UserTaskStatus
from user_tasks.tasks import UserTask

from accounts.models import User
from measuring.configuration.exceptions import MeasuringInstrumentArgosMissingProvision
from measuring.exceptions import (
    ArgosMeasurementMergeDataSetsMeasurementTimesNotMatch,
    ArgosMeasurementTrackCountingFailed,
    MeasurementCreateDataSetMeasuringInstrumentAlreadyExistsException,
    MeasurementDeleteRetryError,
    MeasurementUploadAlreadyExistsException,
    MeasurementUploadException,
    MeasuringInstrumentActivationMissingError,
    MeasuringInstrumentFlatRateExpiredError,
    MeasuringInstrumentFlatRateExpiredQuotaExceededError,
    MeasuringInstrumentFlatRateNotStartedYetError,
    MeasuringInstrumentFlatRateNotStartedYetQuotaExceededError,
    MeasuringInstrumentQuotaExceededError,
)
from measuring.importing.argos import ArgosMeasurementFile
from measuring.importing.base import ParserError
from measuring.models import (
    ArgosMeasurement,
    ArgosMeasurementDataSet,
    ArgosMeasurementUpload,
    FailedMeasurementFile,
    FailedMeasurementUpload,
    Measurement,
    MeasurementDataSet,
    MeasuringInstrument,
    MeasuringSite,
)
from measuring.utils.argos.rdp_track_counting_file_writer import (
    RDPTrackCountingFileWriter,
)
from measuring.utils.datastructures import (
    AnalysisEventsType,
    ArgosAnalysisTrack,
    ArgosMeasurementTimeline,
)
from utils.django.fields import ExpiryFileField
from utils.io import NamedFileWrapper
from utils.tusd import (
    clean_tusd_file,
    get_filename_from_tusd_file,
    open_tusd_file,
    tusd_clean,
)

logger = logging.getLogger(__name__)

TimeFrameDict = typing.Dict[str, typing.Union[datetime.datetime, str]]
TimeFrameList = typing.List[TimeFrameDict]


def convert_list_to_argos_measurement_timelines(
    timelines: TimeFrameList,
    filename1: str,
    filename2: str = None,
    set_file_names: bool = True,
):
    timelines_list = []
    for timeline_dict in timelines:
        if not timeline_dict.get("directory_identifier"):
            timeline_dict["directory_identifier"] = uuid.uuid4().hex
        # noinspection PyArgumentList
        timeline = ArgosMeasurementTimeline(**timeline_dict)
        if set_file_names:
            timeline.set_file_names(filename1, filename2)
        timelines_list.append(timeline)
    return timelines_list


class BaseImportFileStorage(ABC):
    @abstractmethod
    def get_filename_from_path(self, file_path: str) -> str:
        pass

    @abstractmethod
    def open(self, file_path: str):
        pass

    @abstractmethod
    def delete(self, file_path: str):
        pass


class TusImportFileStorage(BaseImportFileStorage):
    def get_filename_from_path(self, file_path: str) -> str:
        return get_filename_from_tusd_file(file_path)

    def open(self, file_path: str, *args, **kwargs):
        return open_tusd_file(file_path, *args, **kwargs)

    def delete(self, file_path: str):
        return clean_tusd_file(file_path)


class DefaultImportFileStorage(BaseImportFileStorage):
    def get_filename_from_path(self, file_path: str) -> str:
        return os.path.splitext(os.path.basename(file_path))[0]

    def open(self, file_path: str, *args, **kwargs):
        return default_storage.open(file_path, *args, **kwargs)

    def delete(self, file_path: str):
        return default_storage.delete(file_path)


@shared_task
def download_measuring_site_static_map(measuring_site_id):
    try:
        measuring_site = MeasuringSite.objects.get(id=measuring_site_id)
    except MeasuringSite.DoesNotExist:
        return

    if measuring_site.download_static_map():
        measuring_site.save()


def _send_mail_on_task(
    mail_to,
    context,
    html_path="measuring/email_object_delete_confirm.html",
    text_path="measuring/email_object_delete_confirm.txt",
):
    if mail_to:
        context["site_name"] = "myTrafficData2.com"
        text_content = render_to_string(text_path, context)
        html_content = render_to_string(html_path, context)
        send_mail(
            subject=context.get("subject", ""),
            message=text_content,
            from_email=None,
            recipient_list=[mail_to],
            html_message=html_content,
        )


class UpdateMeasurementDataSetTask(UserTask):
    @classmethod
    def generate_name(cls, arguments_dict):
        measurement = Measurement.objects.get(id=arguments_dict["measurement_id"])
        name = f"Update {measurement})"
        measuring_instrument = MeasurementDataSet.objects.get(
            id=arguments_dict["data_set_id"]
        ).measuring_instrument
        if measuring_instrument:
            name += f" ({measuring_instrument})"
        return name

    @staticmethod
    def calculate_total_steps(arguments_dict):
        return 100


@shared_task(base=UpdateMeasurementDataSetTask, bind=True)
def update_measurement_from_data_set(
    self, measurement_id, data_set_id, force_old_counting=False
):
    error_code = None
    measurement = ArgosMeasurement.objects.get(id=measurement_id)
    with transaction.atomic():
        try:
            updated = measurement.update_from_data_set(
                ArgosMeasurementDataSet.objects.get(id=data_set_id),
                counting_status_cb=partial(_update_user_task_status_cb, self.status),
                force_old_counting=force_old_counting,
                detect_pedestrian_intermediate_stations=not measurement.is_merge,
            )
        except ArgosMeasurementTrackCountingFailed as exc:
            logger.debug(exc)
            transaction.set_rollback(True)
            error_code = "track_counting_failed"

    if error_code:
        status_dict = {"code": error_code}
        self.status.fail(json.dumps(status_dict))
        return False

    status_dict = {}
    UserTaskArtifact.objects.create(status=self.status, text=json.dumps(status_dict))
    return updated


@shared_task
def update_measurement_directions_from_data_sets(measurement_id):
    ArgosMeasurement.objects.get(id=measurement_id).update_directions_from_data_sets()


def _split_measurement_file_user_task_cb(status: UserTaskStatus, progress: float):
    status.increment_completed_steps((progress * 100) - status.completed_steps)
    logger.info(f"Splitting progress: {status.completed_steps}%")


class BaseMeasurementImportUserTask(UserTask):
    import_type = None

    @classmethod
    def _get_import_storage(
        cls, import_storage_class_name: str
    ) -> BaseImportFileStorage:
        import_storage_class = getattr(
            importlib.import_module(__name__), import_storage_class_name
        )
        return import_storage_class()

    @classmethod
    def generate_name(cls, arguments_dict):
        filepaths = [arguments_dict["filename"]]
        if arguments_dict.get("filename2", None):
            filepaths.append(arguments_dict["filename2"])

        import_storage = cls._get_import_storage(arguments_dict["import_storage_class"])
        filenames = [import_storage.get_filename_from_path(f) for f in filepaths]

        # noinspection PyProtectedMember
        max_name_length = UserTaskStatus._meta.get_field("name").max_length
        name_ellipsis = ".."
        name_dict = {
            "type": cls.import_type + ("" if len(filenames) == 1 else "-merge"),
            "names": [],
        }
        len_left_per_filenames = (
            max_name_length
            - len(name_ellipsis) * len(filenames)  # ellipsis for each name
            - len(filenames) * 2  # quotes for each name
            - (len(filenames) - 1)  # appending space for each name - 1
            - len(json.dumps(name_dict))  # rest of the json object
        ) // len(filenames)
        for filename in filenames:
            name_dict["names"].append(
                (filename[:len_left_per_filenames] + name_ellipsis)
                if len(filename) > len_left_per_filenames
                else filename
            )

        return json.dumps(name_dict)

    @staticmethod
    def calculate_total_steps(arguments_dict):
        return 100


class ImportMeasurementTask(BaseMeasurementImportUserTask):
    import_type = "import"


class SplitImportMeasurementTask(BaseMeasurementImportUserTask):
    import_type = "split"


@shared_task(base=SplitImportMeasurementTask, bind=True)
def split_uploaded_files(
    self: SplitImportMeasurementTask,
    timelines: TimeFrameList,
    filename1: str,
    filename2: str,
    user_id: int,
    import_storage_class: str = None,
):
    logger.info("Starting Splitting process")
    logger.info(f"Files: {filename1}, {filename2}")
    split_result = _split_uploaded_files(
        timelines=convert_list_to_argos_measurement_timelines(
            timelines=timelines,
            filename1=filename1,
            filename2=filename2,
            set_file_names=False,
        ),
        creator_id=user_id,
        import_storage=self._get_import_storage(import_storage_class),
        splitting_status_cb=partial(_split_measurement_file_user_task_cb, self.status),
        task_status=self.status,
    )
    if not split_result:
        self.status.set_state(self.status.FAILED)


@shared_task(base=ImportMeasurementTask, bind=True)
def create_measurement_from_upload(
    self,
    filename,
    user_id,
    measuring_site_id: int = None,
    failed_upload_kwargs: dict = None,
    import_storage_class: str = None,
    import_tracks: bool = True,
    **extra_measurement_kwargs,
):
    with _task_handle_measurement_progressible_import_from_uploaded_files(
        filename,
        measuring_site_id=measuring_site_id,
        user_id=user_id,
        task_status=self.status,
        failed_upload_kwargs=failed_upload_kwargs,
        import_storage=self._get_import_storage(import_storage_class),
        **extra_measurement_kwargs,
    ) as (files, measurement):
        measurement.import_data_set_from_measurement_file(
            files[0],
            creator=User.objects.get(pk=user_id),
            counting_status_cb=partial(_update_user_task_status_cb, self.status),
            import_tracks=import_tracks,
        )


@shared_task(base=ImportMeasurementTask, bind=True)
def create_and_merge_measurement_from_uploads(
    self,
    filename,
    filename2,
    user_id,
    measuring_site_id: int = None,
    import_storage_class: str = None,
    failed_upload_kwargs: dict = None,
    import_tracks: bool = True,
):
    with _task_handle_measurement_progressible_import_from_uploaded_files(
        filename,
        filename2,
        measuring_site_id=measuring_site_id,
        user_id=user_id,
        task_status=self.status,
        failed_upload_kwargs=failed_upload_kwargs,
        is_merge=True,
        is_merge_valid=False,
        import_storage=self._get_import_storage(import_storage_class),
    ) as (files, measurement):
        measurement.merge_data_sets_from_measurement_files(
            *files,
            creator=User.objects.get(pk=user_id),
            import_tracks=import_tracks,
        )


@shared_task(
    retry_kwargs={"max_retries": 3},
    autoretry_for=(MeasurementDeleteRetryError,),
)
def delete_measurement(measurement_id, mail_to=""):
    try:
        measurement = Measurement.objects.get(pk=measurement_id)
    except Measurement.DoesNotExist:
        return False

    email_context = {
        "object_name": _("Measurement"),
        "name": str(measurement),
        "subject": _("Measurement deleted"),
    }

    # delete measurement related files
    measurement_datasets = list(
        ArgosMeasurementDataSet.objects.filter(argos_measurement=measurement.argos)
    )
    try:
        for dataset in measurement_datasets:
            dataset.snapshot.delete(save=False)
            try:
                upload = ArgosMeasurementUpload.objects.get(data_set=dataset)
                for file_field in ArgosMeasurementUpload.FILE_FIELDS:
                    getattr(upload, file_field).delete(save=False)
            except ArgosMeasurementUpload.DoesNotExist:
                logger.warning(
                    "Missing argos_measurement upload for dataset {}".format(dataset)
                )
                continue
    except Exception as e:
        message = "Error occurred when trying to delete uploaded file: {}".format(e)
        logger.exception(message)

        if delete_measurement.request.retries == delete_measurement.max_retries:
            _send_mail_on_task(
                mail_to,
                email_context,
                "measuring/email_measurement_delete_fail.html",
                "measuring/email_measurement_delete_fail.txt",
            )

            return False

        raise MeasurementDeleteRetryError(message) from e
    else:
        measurement.delete()

    _send_mail_on_task(mail_to, email_context)

    return True


def bulk_delete_measurements_from_qs(qs):
    qs.update(is_being_deleted=True)
    # Call delete task for each measurement synchronously.
    # OFC this is highly inefficient.
    # We might want to switch
    # to Django's CASCADE emulation feature by setting the `on_delete` attribute on a
    # measurement model  `measuring_site` foreign key field.
    # We are going to defer this decision for later until we know how complicated
    # deletion might get.
    # If we come to the conclusion that we definitely need to instantiate each
    # Measurement  and delete it explicitly like we are doing it atm an alternative
    # would be using asynchronous celery tasks with  `task.chord` (but consider
    # `task.chord` requires a result backend).
    measurement_ids = qs.values_list("id", flat=True)
    # Example call for using `task.chord`:
    # delete_measurement.chord(
    #   map(delete_measurement.s, measurement_ids)
    # )(delete_site_finally)
    for measurement_id in measurement_ids:
        delete_measurement(measurement_id)


@shared_task
def delete_measuring_site(measuring_site_id, mail_to=""):
    try:
        measuring_site = MeasuringSite.objects.get(pk=measuring_site_id)
    except MeasuringSite.DoesNotExist:
        return False
    # First start the deletion process for all measurements associated
    # with the MeasuringSite
    qs = Measurement.objects.filter(measuring_site=measuring_site)
    bulk_delete_measurements_from_qs(qs)
    # After that, delete the MeasuringSite itself
    measuring_site.delete()
    email_context = {
        "object_name": _("Measuring site"),
        "name": str(measuring_site),
        "subject": _("Measuring site deleted"),
    }
    _send_mail_on_task(mail_to, email_context)

    return True


@shared_task
def delete_measuring_instrument(measuring_instrument_id, mail_to=""):
    try:
        measuring_instrument = MeasuringInstrument.objects.get(
            pk=measuring_instrument_id
        )
    except Measurement.DoesNotExist:
        return False

    # Stop IoT Core communications immediately
    measuring_instrument.deprovision()
    # First start the deletion process for all measurements associated
    # with the MeasuringSite
    qs = Measurement.objects.filter(
        data_sets__measuring_instrument=measuring_instrument.pk
    )
    bulk_delete_measurements_from_qs(qs)
    # After that, delete the MeasuringSite itself
    measuring_instrument.delete()
    email_context = {
        "object_name": _("Measuring instrument"),
        "name": str(measuring_instrument),
        "subject": _("Measuring instrument deleted"),
    }
    _send_mail_on_task(mail_to, email_context)

    return True


@shared_task
def clean_tusd_files(
    retention: datetime.timedelta = datetime.timedelta(days=1),  # noqa: B008
):
    tusd_clean(retention)


@shared_task
def merge_raw_s3_blocks_to_rdp_file(data_set_uuid: str):
    data_set = ArgosMeasurementDataSet.objects.get(uuid=data_set_uuid)
    upload: ArgosMeasurementUpload = data_set.upload

    if not upload.counting_results_dir or data_set.is_endless:
        return

    s3_client = boto3.client("s3", settings.AKC_AWS_REGION_NAME)

    s3_list_objects_response = s3_client.list_objects_v2(
        Bucket=settings.AKC_BUCKET_NAME, Prefix=upload.counting_results_dir
    )
    if not s3_list_objects_response.get("KeyCount", 0):
        logger.error(f"Found nothing in bucket: {settings.AKC_BUCKET_NAME}")
        return

    # File name is {created_ts_seconds}.{created_ts_nanoseconds} so basic string
    # sorting would do the job
    object_keys_list = sorted(
        [item["Key"] for item in s3_list_objects_response["Contents"]]
    )

    rdp_file = io.BytesIO()
    for key in object_keys_list:
        s3_object: dict = s3_client.get_object(Bucket=settings.AKC_BUCKET_NAME, Key=key)
        content_stream: StreamingBody = s3_object.get("Body")
        content = content_stream.read() if content_stream else bytes()
        rdp_file.write(content)

    rdp_file.seek(0)
    upload.tracking_results_file.save(
        ArgosMeasurementFile.RDP_RESULTS_FILE_NAME,
        ContentFile(rdp_file.read(), ArgosMeasurementFile.RDP_RESULTS_FILE_NAME),
    )


@shared_task
def delete_expired_files():
    for model in apps.get_models():
        model: typing.Type[models.Model] = model
        for field in model._meta.get_fields():
            if isinstance(field, ExpiryFileField):
                field: ExpiryFileField = field
                ttl = field.ttl() if callable(field.ttl) else field.ttl

                # Get all models where file field is not null and created at field
                # value is earlier than the ttl of the expiry file field
                # https://stackoverflow.com/questions/4771464/django-queryset-filter-for-blank-filefield
                for obj in model.objects.filter(
                    ~Q(**{field.name: ""}),
                    Q(
                        **{
                            f"{field.model_created_at_field_name}__lte": timezone.now()
                            - ttl
                        }
                    ),
                ):
                    file_field = getattr(obj, field.name)
                    if file_field:
                        file_field.delete()


@shared_task
def auto_terminate_overdue_measurements():
    """Task to auto-terminate overdue or unresponsive measurements"""
    # Not writing extra SQL filters because the function to determine whether
    # counting is complete could be changed through settings
    ongoing_streamed_measurement_datasets = ArgosMeasurementDataSet.objects.filter(
        is_streamed=True
    )
    [
        merge_raw_s3_blocks_to_rdp_file.delay(data_set_uuid=measurement_dataset.uuid)
        for measurement_dataset in ongoing_streamed_measurement_datasets
        if measurement_dataset.is_counting_complete
        and not measurement_dataset.is_streamed_counting_terminated
    ]


def handle_measurement_exceptions(exc, filenames=None):
    error_kwargs = {}
    files_to_clean_on_error = []
    backup_files_on_error = False

    # Mapping between exception types and error codes
    if isinstance(exc, MeasuringInstrumentActivationMissingError):
        logger.debug(exc)
        error_code = "instrument_activation_missing"
    elif isinstance(exc, MeasuringInstrumentArgosMissingProvision):
        logger.debug(exc)
        error_code = "not_provisioned_yet"
    elif isinstance(exc, MeasuringInstrumentQuotaExceededError):
        logger.debug(exc)
        error_code = "instrument_quota_exceeded"
    elif isinstance(exc, MeasuringInstrumentFlatRateExpiredError):
        logger.debug(exc)
        error_code = "instrument_flat_rate_expired"
    elif isinstance(exc, MeasuringInstrumentFlatRateNotStartedYetError):
        logger.debug(exc)
        error_code = "instrument_flat_rate_not_started_yet"
    elif isinstance(exc, MeasuringInstrumentFlatRateExpiredQuotaExceededError):
        logger.debug(exc)
        error_code = "instrument_flat_rate_expired_quota_exceeded"
    elif isinstance(exc, MeasuringInstrumentFlatRateNotStartedYetQuotaExceededError):
        logger.debug(exc)
        error_code = "instrument_flat_rate_not_started_yet_quota_exceeded"
    elif isinstance(exc, MeasurementUploadAlreadyExistsException):
        logger.debug(exc)
        error_code = "upload_already_exists"
        error_kwargs = dict(
            measurement_id=exc.measurement_id,
            measurement_type="argos",
        )
        files_to_clean_on_error = filenames or []
    elif isinstance(exc, ArgosMeasurementMergeDataSetsMeasurementTimesNotMatch):
        logger.debug(exc)
        error_code = "periods_not_match"
    elif isinstance(
        exc, MeasurementCreateDataSetMeasuringInstrumentAlreadyExistsException
    ):
        logger.debug(exc)
        error_code = "instrument_exists"
    elif isinstance(exc, (ParserError, MeasurementUploadException)):
        logger.exception(exc)
        error_code = "invalid_file"
        backup_files_on_error = True
    else:
        # For generic exception
        logger.exception(exc)
        error_code = "unknown"
        error_kwargs = dict(message=str(exc))

    return (
        error_code,
        error_kwargs,
        files_to_clean_on_error,
        backup_files_on_error,
    )


@contextmanager
def _task_handle_measurement_progressible_import_from_uploaded_files(
    *filenames,
    measuring_site_id,
    user_id,
    task_status,
    failed_upload_kwargs: dict,
    import_storage: BaseImportFileStorage,
    **measurement_kwargs,
):
    assert failed_upload_kwargs, (
        "Failed upload kwargs not provided. This data is necessary to report failed"
        " measurement uploads properly. Should contain 'creator_user_id', "
        " 'creator_organization_id', and 'creator_device_id'(Optional)"
    )
    failed_upload_kwargs = failed_upload_kwargs if failed_upload_kwargs else {}
    error_exc = None

    with transaction.atomic():
        measurement = ArgosMeasurement.objects.create(
            measuring_site=(
                MeasuringSite.objects.get(id=measuring_site_id)
                if measuring_site_id
                else None
            ),
            creator_id=user_id,
            **measurement_kwargs,
        )

        with ExitStack() as stack:
            files = [
                stack.enter_context(import_storage.open(f_name)) for f_name in filenames
            ]
            error_code = None
            error_kwargs = {}

            # Hacky (TODO: side effects?):
            for f, f_name in zip(files, filenames):
                try:
                    f.name = import_storage.get_filename_from_path(f_name)
                except IOError:
                    pass

            try:
                yield files, measurement
            except Exception as exc:
                (
                    error_code,
                    error_kwargs,
                    files_to_clean_on_error,
                    backup_files_on_error,
                ) = handle_measurement_exceptions(exc, filenames)

                if error_code == "unknown":
                    error_exc = exc

            else:
                for filename in filenames:
                    import_storage.delete(filename)
            finally:
                if error_code is not None:
                    transaction.set_rollback(True)

    if error_code:
        status_dict = {
            "code": error_code,
        }
        status_dict.update(error_kwargs)
        if backup_files_on_error:
            failed_upload = FailedMeasurementUpload.objects.create(
                task_status=task_status,
                error_code=error_code,
                error_text=json.dumps(status_dict),
                **failed_upload_kwargs,
            )

            for filename in filenames:
                with import_storage.open(filename) as original_file:
                    try:
                        FailedMeasurementFile.objects.create(
                            file=File(
                                original_file,
                                filename,
                            ),
                            failed_upload=failed_upload,
                        )
                    except SuspiciousFileOperation:
                        logger.exception("Failed to backup failed measurement file.")

            status_dict["failed_measurement_upload_id"] = failed_upload.id

        # Clean files after copy
        for filename in files_to_clean_on_error:
            import_storage.delete(filename)

        task_status.fail(json.dumps(status_dict))

        if error_exc:
            raise error_exc

        return

    UserTaskArtifact.objects.create(
        status=task_status,
        text=json.dumps({"measurement_id": measurement.pk}),
    )


def _update_user_task_status_cb(
    status: UserTaskStatus, counting_status: CountingStatus
):
    counting_ratio = round(
        counting_status.mot_file_current_pos / counting_status.mot_file_total_size * 100
    )
    if counting_ratio > status.completed_steps:
        status.increment_completed_steps(counting_ratio - status.completed_steps)


def _split_uploaded_file(
    filename: str,
    creator: User,
    timelines: typing.List[ArgosMeasurementTimeline],
    import_storage: BaseImportFileStorage,
    current_file: int = 1,
    splitting_status_cb: typing.Callable = None,
):
    with import_storage.open(filename) as file_obj:
        (
            measurement_file_obj,
            measuring_instrument,
        ) = ArgosMeasurementDataSet.objects.verify_file_validity(file_obj, creator)
        measurement_start = measurement_file_obj.envelope.time
        tracking_results_file = NamedFileWrapper(
            *measurement_file_obj.extract_tracking_results_file()
        )

        # Prepare timelines
        for timeline in timelines:
            timeline.rdp_writer_f = default_storage.open(
                timeline.tracking_results_filepath, "wb"
            )

            if timeline.start != measurement_start:
                timeline.standard_delta = datetime.timedelta(
                    seconds=(timeline.start - measurement_start).total_seconds()
                )

        splitting_counter = 0
        active_tracks = ActiveTracks()
        src_file_processor = process_src_file(tracking_results_file, active_tracks)

        # Filter events based on timeline and convert mot to rdp if needed
        last_datetime_desired = max(timeline.end for timeline in timelines)
        total_seconds = (last_datetime_desired - measurement_start).total_seconds()

        envelope = copy.copy(measurement_file_obj.envelope)

        # Add data start event appropriately for mot files
        # In case of RDP files, it will show up in the iteration of
        # src_file_processor and be processed there
        writer = RDPTrackCountingFileWriter()
        if tracking_results_file.name != ArgosMeasurementFile.RDP_RESULTS_FILE_NAME:
            for timeline in timelines:
                writer.write_data_block_to_file(
                    file=timeline.rdp_writer_f,
                    analysis_event=writer.generate_start_event(
                        data_start=timeline.start,
                        data_end=timeline.end,
                        config_f=measurement_file_obj.extract_configuration_file()[0],
                        image_f=measurement_file_obj.extract_snapshot_file()[0],
                    ),
                )

        latest_timestamp_of_event = None
        for proto_event in src_file_processor:
            proto_event: AnalysisEventsType = proto_event
            splitting_counter += 1
            try:
                # This, in theory, should never conflict with the start event writing
                # above since this type of event will only be yielded when we're reading
                # a rdp file in which case, we will not write start events to timelines
                # in the block above
                if isinstance(proto_event, events_pb2.AnalysisStartEvent):
                    for timeline in timelines:
                        writer.write_data_block_to_file(
                            file=timeline.rdp_writer_f,
                            analysis_event=writer.get_start_event_copy_with_adjusted_time(
                                analysis_event=proto_event,
                                data_start=timeline.start,
                                data_end=timeline.end,
                            ),
                        )
                if (
                    isinstance(proto_event, events_pb2.AnalysisDataEvent)
                    and proto_event.tracks
                ):
                    message_to_dict_kwargs = {
                        "including_default_value_fields": True,
                        "preserving_proto_field_name": True,
                        "descriptor_pool": events_pb2.DESCRIPTOR,
                    }
                    # If any point of track in the event overlaps with the
                    # timeline edges, we count that event in
                    first_track = ArgosAnalysisTrack(
                        **MessageToDict(
                            proto_event.tracks[0],
                            **message_to_dict_kwargs,
                        )
                    )
                    last_track = ArgosAnalysisTrack(
                        **MessageToDict(
                            proto_event.tracks[-1],
                            **message_to_dict_kwargs,
                        )
                    )
                    earliest_timestamp_of_event = first_track.first_timestamp
                    latest_timestamp_of_event = last_track.last_timestamp
                    if (
                        earliest_timestamp_of_event
                        and earliest_timestamp_of_event.year < 2000
                    ):
                        earliest_timestamp_of_event = (
                            measurement_start
                            + datetime.timedelta(
                                seconds=earliest_timestamp_of_event.timestamp()
                            )
                        )
                    if (
                        latest_timestamp_of_event
                        and latest_timestamp_of_event.year < 2000
                    ):
                        latest_timestamp_of_event = (
                            measurement_start
                            + datetime.timedelta(
                                seconds=latest_timestamp_of_event.timestamp()
                            )
                        )

                    # For each timeline, check if this event should be written in it
                    for timeline in timelines:
                        # Skip if the entire event is out of this timeline's edges
                        if (
                            timeline.completed
                            or latest_timestamp_of_event < timeline.start
                        ):
                            continue
                        # If the first track point in this event has passed
                        # timeline.end, then this timeline is completed.
                        if timeline.end < earliest_timestamp_of_event:
                            timeline.completed = False
                            continue

                        writer.write_data_block_to_file(
                            file=timeline.rdp_writer_f,
                            analysis_event=proto_event,
                        )

                    if (
                        all([timeline.completed for timeline in timelines])
                        or last_datetime_desired < earliest_timestamp_of_event
                    ):
                        break

            except (InvalidTrackTimeError, TrackCountingFileError) as exc:
                logger.warning("RDP Data Event Error: {}".format(exc))
                continue
            finally:
                # Progress logging every 50 events (roughly 50 minutes of data)
                if (
                    splitting_status_cb
                    and latest_timestamp_of_event
                    and int(splitting_counter % 50) == 0
                ):
                    splitting_status_cb(
                        (latest_timestamp_of_event - measurement_start).total_seconds()
                        / total_seconds
                    )

        # This is fine because stop event has no useful info. Later on, we might
        # need to read from the rdp file
        [
            writer.write_data_block_to_file(
                file=timeline.rdp_writer_f,
                analysis_event=writer.generate_stop_event(),
            )
            for timeline in timelines
        ]

        for timeline in timelines:
            if not timeline.rdp_writer_f:
                # TODO: Something went wrong here. Report?
                continue
            timeline.rdp_writer_f.close()

            with import_storage.open(
                timeline.get_argos_file_path(file_number=current_file), "wb"
            ) as timeline_argos_file:
                envelope.key = "strong_zip_password"
                envelope.signature = None
                envelope.time = timeline.start
                envelope.end_time = timeline.end

                ArgosMeasurementFile.create(
                    envelope=envelope,
                    snapshot_f=measurement_file_obj.extract_snapshot_file()[0],
                    configuration_f=measurement_file_obj.extract_configuration_file()[
                        0
                    ],
                    tracking_results_f=default_storage.open(
                        timeline.tracking_results_filepath, "rb"
                    ),
                    counting_results_f=None,
                    is_rdp=True,
                ).to_file(timeline_argos_file)

        if splitting_status_cb:
            splitting_status_cb(1)


def _split_uploaded_files(
    timelines: typing.List[ArgosMeasurementTimeline],
    creator_id: int,
    import_storage: BaseImportFileStorage,
    splitting_status_cb: typing.Callable = None,
    task_status=None,
):
    creator = apps.get_model("accounts", "User").objects.get(pk=creator_id)
    n_files = 2 if timelines[0].tus_filename_2 else 1

    total_hours = math.ceil(
        sum(
            (timeline.end - timeline.start).total_seconds() / 3600
            for timeline in timelines
        )
    )

    for file in filter(
        None, [timelines[0].tus_filename_1, timelines[0].tus_filename_2]
    ):
        with import_storage.open(file) as f_obj:
            try:
                ArgosMeasurementDataSet.objects.verify_file_validity(
                    f_obj, creator, measurement_quota=total_hours
                )
            except Exception as exc:
                error_code, error_kwargs, *_ = handle_measurement_exceptions(exc)
                status_dict = {
                    "code": error_code,
                    "message": str(exc),
                    **error_kwargs,
                }
                task_status.fail(json.dumps(status_dict))
                import_storage.delete(file)
                if error_code == "unknown":
                    raise

                raise ValidationError(exc, code=error_code)

    def splitting_status_cb_wrapper(offset: int, progress: float):
        return splitting_status_cb(offset + (progress / n_files))

    logger.info("Creating first file.")
    split_function_kwargs = {
        "timelines": timelines,
        "creator": creator,
        "import_storage": import_storage,
    }

    try:
        _split_uploaded_file(
            timelines[0].tus_filename_1,
            current_file=1,
            splitting_status_cb=partial(splitting_status_cb_wrapper, 0),
            **split_function_kwargs,
        )
    finally:
        import_storage.delete(timelines[0].tus_filename_1)
    if timelines[0].tus_filename_2:
        logger.info("Creating second file.")
        try:
            _split_uploaded_file(
                timelines[0].tus_filename_2,
                current_file=2,
                splitting_status_cb=partial(splitting_status_cb_wrapper, 0.5),
                **split_function_kwargs,
            )
        finally:
            import_storage.delete(timelines[0].tus_filename_2)
    return True


class UserTaskStatusCache:
    _CACHE_KEY_PREFIX = "user-tasks/measuring/"
    _DEFAULT_TIMEOUT = 60 * 60 * 5

    def __init__(self, cache_key: str, timeout: int = _DEFAULT_TIMEOUT):
        self._timeout = timeout if timeout is not None else self._DEFAULT_TIMEOUT
        self._cache_key = self._get_prepared_cache_key(cache_key)

    def set(self, task_id):
        cache.set(self._cache_key, task_id, self._timeout)

    def get(self):
        task_id = cache.get(self._cache_key)
        if task_id is None:
            return task_id
        # "Feels right" to not filter UserTaskStatus objects by user here.
        # So even when uploading file with a different user the file does not
        # get imported again whilst import is running. UI should show an error
        # when trying to poll on the returned task id.
        if not UserTaskStatus.objects.filter(
            task_id=task_id,
            state__in=[UserTaskStatus.PENDING, UserTaskStatus.IN_PROGRESS],
        ).exists():
            cache.delete(self._cache_key)
            return None
        return task_id

    def _get_prepared_cache_key(self, cache_key):
        hash_key = hashlib.sha256(str(cache_key).encode()).hexdigest()
        cache_key = (
            f"{self._CACHE_KEY_PREFIX}{hash_key[:250 - len(self._CACHE_KEY_PREFIX)]}"
        )
        return cache_key


class ImportMeasurementUserTaskStatusCache(UserTaskStatusCache):
    _CACHE_KEY_PREFIX = "user-tasks/import/measurement/"


class UpdateMeasurementDataSetUserTaskStatusCache(UserTaskStatusCache):
    _CACHE_KEY_PREFIX = "user-tasks/update/measurement-dataset/"


class SplitArgosMeasurementsUserTaskStatusCache(UserTaskStatusCache):
    _CACHE_KEY_PREFIX = "user-tasks/split/measurement/"
