import dataclasses
import json
import logging
import os
import signal
import subprocess
import sys
import typing
import uuid
from abc import ABC, abstractmethod
from importlib import import_module

import boto3
import psutil
from botocore.exceptions import ClientError
from celery import chain, current_app
from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.core.serializers.json import DjangoJSONEncoder
from django.dispatch import receiver
from user_tasks.models import UserTaskStatus

from accounts.models import User
from measuring.models import ArgosMeasurement, MeasurementDataSet
from measuring.tasks import (
    DefaultImportFileStorage,
    TimeFrameList,
    TusImportFileStorage,
    UpdateMeasurementDataSetUserTaskStatusCache,
    convert_list_to_argos_measurement_timelines,
    create_and_merge_measurement_from_uploads,
    create_measurement_from_upload,
    split_uploaded_files,
    update_measurement_from_data_set,
)
from measuring.utils.datastructures import ArgosMeasurementTimeline
from utils.user_tasks.helpers import create_user_task_status
from utils.user_tasks.signals import user_task_cancel


@dataclasses.dataclass
class ArgosSplitTaskKwargs:
    timelines: typing.List[ArgosMeasurementTimeline]
    filename1: str
    filename2: str
    user_id: int
    import_storage_class: str


@dataclasses.dataclass
class ArgosSplitJobConfig:
    measuring_site_id: int
    split_task_config: ArgosSplitTaskKwargs
    merge: bool
    user_id: int
    device_id: int
    import_task_configs: list = dataclasses.field(default_factory=list)

    @property
    def timelines_as_dict(self) -> typing.List[dict]:
        return [
            dataclasses.asdict(timeline)
            for timeline in self.split_task_config.timelines
        ]


class ArgosImportAndCountUnknownJobControllerException(Exception):
    """Raised when JobController is unknown"""


class BaseArgosImportAndCountJobControllerException(Exception):
    pass


class BaseArgosImportAndCountJobController(ABC):
    @classmethod
    def submit_import_job(
        cls,
        argos_tusd_file: str,
        user_id: int,
        measuring_site_id: int = None,
        device_id: typing.Optional[int] = None,
        timelines: TimeFrameList = None,
        merge_with_argos_tusd_file: typing.Optional[str] = None,
        **kwargs,
    ):

        if timelines:
            split_job_configuration = cls._get_split_job_config(
                argos_tusd_file=argos_tusd_file,
                user_id=user_id,
                measuring_site_id=measuring_site_id,
                device_id=device_id,
                timelines=timelines,
                merge_with_argos_tusd_file=merge_with_argos_tusd_file,
            )
            task_id = cls._submit_split_import_job(
                split_job_configuration,
                **kwargs,
            )

        elif merge_with_argos_tusd_file:
            assert (
                merge_with_argos_tusd_file
            ), "Please provide `merge_with_argos_tusd_file`"
            task_id = cls._submit_merge_import_job(
                argos_tusd_file,
                user_id,
                merge_with_argos_tusd_file,
                measuring_site_id,
                device_id,
                **kwargs,
            )
        else:
            task_id = cls._submit_simple_import_job(
                argos_tusd_file, user_id, measuring_site_id, device_id, **kwargs
            )

        return task_id

    @classmethod
    def submit_update_job(
        cls,
        measurement: ArgosMeasurement,
        user_id: int,
        force_old_counting: bool = False,
        **kwargs,
    ) -> str:
        task_status_cache = UpdateMeasurementDataSetUserTaskStatusCache(measurement.pk)
        task_id = task_status_cache.get()
        if task_id:
            return task_id
        task_id = cls._submit_update_job(
            measurement, user_id, force_old_counting, **kwargs
        )
        task_status_cache.set(task_id)
        return task_id

    @classmethod
    def _get_split_job_config(
        cls,
        argos_tusd_file: str,
        user_id: int,
        measuring_site_id: int = None,
        device_id: typing.Optional[int] = None,
        timelines: TimeFrameList = None,
        merge_with_argos_tusd_file: typing.Optional[str] = None,
    ) -> ArgosSplitJobConfig:

        sorted_timelines = sorted(timelines, key=lambda x: x["start"])
        timelines_list = convert_list_to_argos_measurement_timelines(
            timelines=sorted_timelines,
            filename1=argos_tusd_file,
            filename2=merge_with_argos_tusd_file,
            set_file_names=True,
        )

        job_config = ArgosSplitJobConfig(
            measuring_site_id=measuring_site_id,
            split_task_config=ArgosSplitTaskKwargs(
                timelines=timelines_list,
                filename1=argos_tusd_file,
                filename2=merge_with_argos_tusd_file,
                user_id=user_id,
                import_storage_class=TusImportFileStorage.__name__,
            ),
            merge=bool(merge_with_argos_tusd_file),
            user_id=user_id,
            device_id=device_id,
        )

        measurement_info_kwargs = dict(
            measuring_site_id=measuring_site_id,
            user_id=user_id,
            import_storage_class=TusImportFileStorage.__name__,
        )

        job_config.import_task_configs = []
        for timeline in timelines_list:
            extra_kwargs = (
                dict(filename2=timeline.get_argos_file_path(file_number=2))
                if merge_with_argos_tusd_file
                else {}
            )
            job_config.import_task_configs.append(
                dict(
                    filename=timeline.get_argos_file_path(),
                    **extra_kwargs,
                    **measurement_info_kwargs,
                )
            )
        return job_config

    @classmethod
    @abstractmethod
    def terminate(cls, task_id: str, reason: str) -> None:
        pass

    @classmethod
    @abstractmethod
    def _submit_simple_import_job(
        cls,
        argos_tusd_file: str,
        user_id: int,
        measuring_site_id: int = None,
        device_id: typing.Optional[int] = None,
        **kwargs,
    ) -> str:
        pass

    @classmethod
    @abstractmethod
    def _submit_split_import_job(
        cls, split_job_configuration: ArgosSplitJobConfig, **kwargs
    ) -> str:
        pass

    @classmethod
    @abstractmethod
    def _submit_merge_import_job(
        cls,
        argos_tusd_file: str,
        user_id: int,
        merge_with_argos_tusd_file: str,
        measuring_site_id: int = None,
        device_id: typing.Optional[int] = None,
        **kwargs,
    ) -> str:
        pass

    @classmethod
    @abstractmethod
    def _submit_update_job(
        cls,
        measurement: ArgosMeasurement,
        user_id: int,
        force_old_counting: bool = False,
        **kwargs,
    ) -> str:
        pass


class AwsBatchArgosImportAndCountJobController(BaseArgosImportAndCountJobController):
    _JOB_QUEUE = "ArgosImportAndCountJobQueue"
    _JOB_DEF_TMPL = "Argos{}JobDef"

    @classmethod
    def _submit_import_job(
        cls,
        argos_tusd_file: str,
        user_id: int,
        measuring_site_id: int = None,
        device_id: typing.Optional[int] = None,
        timelines: TimeFrameList = None,
        merge_with_argos_tusd_file: typing.Optional[str] = None,
        import_tracks: bool = True,
    ):
        parameters = {
            "tusd_file": argos_tusd_file,
            "user_id": str(user_id),
            "measuring_site_id": str(measuring_site_id or 0),
            "device_id": str(device_id or 0),
        }

        if timelines:
            job_type = "SplitImport"
            parameters["timelines_json_dict"] = json.dumps(
                timelines, cls=DjangoJSONEncoder
            )
        elif merge_with_argos_tusd_file:
            job_type = "MergeImport"
            parameters["merge_with_tusd_file"] = merge_with_argos_tusd_file
        else:
            job_type = "Import"

        job_definition = cls._JOB_DEF_TMPL.format(job_type)
        if timelines:
            parameters["timelines_json_dict"] = json.dumps(
                timelines, cls=DjangoJSONEncoder
            )
        if merge_with_argos_tusd_file:
            parameters["merge_with_tusd_file"] = merge_with_argos_tusd_file

        parameters["import_tracks"] = str(int(import_tracks))

        client = boto3.client("batch")
        try:
            response = client.submit_job(
                jobDefinition=job_definition,
                jobName=(
                    f"{job_type}_"
                    f"{argos_tusd_file[:25]}_"
                    f"uid{user_id}_"
                    f"msid{measuring_site_id}"
                ),
                jobQueue=cls._JOB_QUEUE,
                parameters=parameters,
            )
        except (
            client.exceptions.ClientException,
            client.exceptions.ServerException,
            ClientError,
        ) as exc:
            raise BaseArgosImportAndCountJobControllerException(exc) from exc

        return response["jobId"]

    @classmethod
    def terminate(cls, task_id: str, reason: str) -> None:
        client = boto3.client("batch")
        try:
            client.terminate_job(jobId=task_id, reason=reason)
        except (
            client.exceptions.ClientException,
            client.exceptions.ServerException,
            ClientError,
        ) as exc:
            raise BaseArgosImportAndCountJobControllerException(exc) from exc

    @classmethod
    def _submit_simple_import_job(
        cls,
        argos_tusd_file: str,
        user_id: int,
        measuring_site_id: int = None,
        device_id: typing.Optional[int] = None,
        import_tracks: bool = True,
        **kwargs,
    ) -> str:
        return cls._submit_import_job(
            argos_tusd_file,
            user_id,
            measuring_site_id=measuring_site_id,
            device_id=device_id,
            import_tracks=import_tracks,
        )

    @classmethod
    def _submit_split_import_job(
        cls, config: ArgosSplitJobConfig, import_tracks: bool = True, **kwargs
    ) -> str:
        return cls._submit_import_job(
            argos_tusd_file=config.split_task_config.filename1,
            user_id=config.user_id,
            measuring_site_id=config.measuring_site_id,
            device_id=config.device_id,
            timelines=config.timelines_as_dict,
            merge_with_argos_tusd_file=config.split_task_config.filename2,
            import_tracks=import_tracks,
        )

    @classmethod
    def _submit_merge_import_job(
        cls,
        argos_tusd_file: str,
        user_id: int,
        merge_with_argos_tusd_file: str,
        measuring_site_id: int = None,
        device_id: typing.Optional[int] = None,
        import_tracks: bool = True,
        **kwargs,
    ) -> str:
        return cls._submit_import_job(
            argos_tusd_file,
            user_id,
            measuring_site_id=measuring_site_id,
            device_id=device_id,
            merge_with_argos_tusd_file=merge_with_argos_tusd_file,
            import_tracks=import_tracks,
        )

    @classmethod
    def _submit_update_job(
        cls,
        measurement: ArgosMeasurement,
        user_id: int,
        force_old_counting: bool = False,
        **_kwargs,
    ) -> str:
        parameters = {
            "measurement_id": str(measurement.id),
            "user_id": str(user_id),
            "force_old_counting": str(int(bool(force_old_counting))),
        }

        client = boto3.client("batch")
        try:
            response = client.submit_job(
                jobDefinition=cls._JOB_DEF_TMPL.format("Update"),
                jobName=f"Update_mid{measurement.id}_uid{user_id}",
                jobQueue=cls._JOB_QUEUE,
                parameters=parameters,
            )
        except (
            client.exceptions.ClientException,
            client.exceptions.ServerException,
            ClientError,
        ) as exc:
            raise BaseArgosImportAndCountJobControllerException(exc) from exc

        return response["jobId"]


class CeleryTaskArgosImportAndCountJobController(BaseArgosImportAndCountJobController):
    @classmethod
    def terminate(cls, task_id: str, reason: str) -> None:
        # CAUTION: see not in doc
        # https://docs.celeryq.dev/en/latest/userguide/workers.html#revoke-revoking-tasks
        # The terminate option is a last resort for administrators when a task is stuck.
        # It’s not for terminating the task, it’s for terminating the process that’s
        # executing the task, and that process may have already started processing
        # another task at the point when the signal is sent,
        # so for this reason you must never call this programmatically.
        # DOES NOT WORK! SEE https://github.com/celery/celery/issues/7529
        current_app.control.revoke(task_id, terminate=True, signal="SIGKILL")

    @classmethod
    def _get_failed_upload_kwargs(
        cls, user_id: int, device_id: typing.Optional[int] = None
    ):
        failed_upload_kwargs = {
            "creator_user_id": user_id,
            "creator_organization_id": User.objects.get(id=user_id).organization_id,
        }
        if device_id:
            failed_upload_kwargs["creator_device_id"] = device_id
        return failed_upload_kwargs

    @classmethod
    def _submit_simple_import_job(
        cls,
        argos_tusd_file: str,
        user_id: int,
        measuring_site_id: int = None,
        device_id: typing.Optional[int] = None,
        task_id: str = None,
        import_tracks: bool = True,
    ) -> str:
        user_task_status = create_user_task_status(
            create_measurement_from_upload,
            user_id,
            name=create_measurement_from_upload.generate_name(
                {
                    "filename": argos_tusd_file,
                    "import_storage_class": TusImportFileStorage.__name__,
                }
            ),
            task_id=task_id,
        )
        create_measurement_from_upload.apply_async(
            args=[
                argos_tusd_file,
                user_id,
            ],
            kwargs={
                "measuring_site_id": measuring_site_id,
                "failed_upload_kwargs": cls._get_failed_upload_kwargs(
                    user_id, device_id
                ),
                "import_storage_class": TusImportFileStorage.__name__,
                "import_tracks": import_tracks,
            },
            task_id=user_task_status.task_id,
        )
        # return result.task_id # might be a Mock, which cannot be cached
        return user_task_status.task_id

    @classmethod
    def _submit_split_import_job(
        cls,
        config: ArgosSplitJobConfig,
        task_id: str = None,
        import_tracks: bool = True,
    ) -> str:
        # TODO: Error handling and artifact creation on error
        split_task_config = config.split_task_config
        task_name_arguments = {
            "filename": split_task_config.filename1,
            "filename2": split_task_config.filename2,
        }
        parent_task_status = create_user_task_status(
            task_class=chain,
            user_id=split_task_config.user_id,
            name=f"Split import (MeasuringSite Id: {config.measuring_site_id})",
            total_steps=100 * (1 + len(split_task_config.timelines)),
            task_id=task_id,
            is_container=True,
        )

        split_user_task_status = create_user_task_status(
            task_class=split_uploaded_files,
            user_id=config.user_id,
            parent=parent_task_status,
            name=split_uploaded_files.generate_name(
                dict(
                    import_storage_class=TusImportFileStorage.__name__,
                    **task_name_arguments,
                )
            ),
        )
        task_si = split_uploaded_files.si(**dataclasses.asdict(split_task_config))
        task_si.set(task_id=split_user_task_status.task_id)
        tasks = [task_si]

        failed_upload_kwargs = cls._get_failed_upload_kwargs(
            config.user_id, config.device_id
        )
        if not config.merge:
            for import_task_config in config.import_task_configs:
                import_user_task_status = create_user_task_status(
                    task_class=create_measurement_from_upload,
                    user_id=config.user_id,
                    parent=parent_task_status,
                    name=create_measurement_from_upload.generate_name(
                        dict(
                            import_storage_class=DefaultImportFileStorage.__name__,
                            **task_name_arguments,
                        )
                    ),
                )
                task_si = create_measurement_from_upload.si(
                    **import_task_config,
                    failed_upload_kwargs=failed_upload_kwargs,
                    import_tracks=import_tracks,
                )
                task_si.set(task_id=import_user_task_status.task_id)
                tasks.append(task_si)
        else:
            for import_task_config in config.import_task_configs:
                merge_user_task_status = create_user_task_status(
                    task_class=create_and_merge_measurement_from_uploads,
                    user_id=config.user_id,
                    parent=parent_task_status,
                    name=create_and_merge_measurement_from_uploads.generate_name(
                        dict(
                            import_storage_class=DefaultImportFileStorage.__name__,
                            **task_name_arguments,
                        )
                    ),
                )
                task_si = create_and_merge_measurement_from_uploads.si(
                    **import_task_config,
                    failed_upload_kwargs=failed_upload_kwargs,
                    import_tracks=import_tracks,
                )
                task_si.set(task_id=merge_user_task_status.task_id)
                tasks.append(task_si)

        chain(*tasks).apply_async()
        return parent_task_status.task_id

    @classmethod
    def _submit_merge_import_job(
        cls,
        argos_tusd_file: str,
        user_id: int,
        merge_with_argos_tusd_file: str,
        measuring_site_id: int = None,
        device_id: typing.Optional[int] = None,
        task_id: str = None,
        import_tracks: bool = True,
    ) -> str:

        user_task_status = create_user_task_status(
            create_and_merge_measurement_from_uploads,
            user_id,
            name=create_and_merge_measurement_from_uploads.generate_name(
                {
                    "filename": argos_tusd_file,
                    "filename2": merge_with_argos_tusd_file,
                    "import_storage_class": TusImportFileStorage.__name__,
                }
            ),
            task_id=task_id,
        )
        create_and_merge_measurement_from_uploads.apply_async(
            args=[
                argos_tusd_file,
                merge_with_argos_tusd_file,
                user_id,
            ],
            kwargs={
                "measuring_site_id": measuring_site_id,
                "failed_upload_kwargs": cls._get_failed_upload_kwargs(
                    user_id, device_id
                ),
                "import_storage_class": TusImportFileStorage.__name__,
                "import_tracks": import_tracks,
            },
            task_id=user_task_status.task_id,
        )

        # return result.task_id # might be a Mock, which cannot be cached
        return user_task_status.task_id

    @classmethod
    def _submit_update_job(
        cls,
        measurement: ArgosMeasurement,
        user_id: int,
        force_old_counting: bool = False,
        task_id: str = None,
    ) -> str:

        data_sets = list(
            measurement.argos_data_sets.filter(
                data_status=MeasurementDataSet.DATA_STATUS_STALE
            ).order_by("id")
        )

        parent_task_status = (
            create_user_task_status(
                chain,
                user_id,
                name=f"Update measurement {measurement}",
                task_id=task_id,
                total_steps=100 * len(data_sets),
                is_container=True,
            )
            if len(data_sets) > 1
            else None
        )

        tasks = []
        user_task_status = None
        for data_set in data_sets:
            user_task_status = create_user_task_status(
                update_measurement_from_data_set,
                user_id,
                name=update_measurement_from_data_set.generate_name(
                    {"measurement_id": measurement.pk, "data_set_id": data_set.pk}
                ),
                parent=parent_task_status,
                task_id=task_id if not parent_task_status else None,
            )

            task_si = update_measurement_from_data_set.si(
                measurement_id=measurement.pk,
                data_set_id=data_set.pk,
                force_old_counting=force_old_counting,
            )
            task_si.set(task_id=user_task_status.task_id)
            tasks.append(task_si)

        chain(*tasks).apply_async()
        return (
            parent_task_status.task_id
            if parent_task_status
            else user_task_status.task_id
        )


class SubprocessArgosImportAndCountJobController(BaseArgosImportAndCountJobController):
    _CACHE_PREFIX = "subprocess_argos_import_and_count_job_controller"
    _CACHE_TASK_ID_PID_TMPL = f"{_CACHE_PREFIX}_task_id_{{task_id}}_pid"
    _JOB_ID_ENV = "AWS_BATCH_JOB_ID"

    @classmethod
    def terminate(cls, task_id: str, reason: str) -> None:
        pid = cls._read_pid_from_cache(task_id)
        if not pid:
            return
        proc = psutil.Process(pid)
        env = proc.environ()
        if env.get(cls._JOB_ID_ENV, None) != task_id:
            return
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError as e:
            logging.warning(f"Error terminating process: {e}")

    @classmethod
    def _submit_import_job(
        cls,
        argos_tusd_file: str,
        user_id: int,
        measuring_site_id: int = None,
        device_id: typing.Optional[int] = None,
        timelines: TimeFrameList = None,
        merge_with_argos_tusd_file: typing.Optional[str] = None,
        import_tracks: bool = True,
    ):
        command = [
            "importargosmeasurementfilefromtusd",
            argos_tusd_file,
            "--user-id",
            str(user_id),
        ]

        if measuring_site_id is not None:
            command += ["--measuring-site-id", str(measuring_site_id)]

        if device_id is not None:
            command += ["--device-id", str(device_id)]

        if merge_with_argos_tusd_file:
            command += ["--merge-with", merge_with_argos_tusd_file]

        if timelines:
            timelines_json_dict = json.dumps(timelines, cls=DjangoJSONEncoder)
            command += ["--timelines-json-dict", timelines_json_dict]

        command += ["--import-tracks", str(int(import_tracks))]

        return cls._run_command(command)

    @classmethod
    def _submit_simple_import_job(
        cls,
        argos_tusd_file: str,
        user_id: int,
        measuring_site_id: int = None,
        device_id: typing.Optional[int] = None,
        import_tracks: bool = True,
        **kwargs,
    ) -> str:

        return cls._submit_import_job(
            argos_tusd_file,
            user_id,
            measuring_site_id=measuring_site_id,
            device_id=device_id,
            import_tracks=import_tracks,
        )

    @classmethod
    def _submit_split_import_job(
        cls, config: ArgosSplitJobConfig, import_tracks: bool = True, **kwargs
    ) -> str:
        return cls._submit_import_job(
            argos_tusd_file=config.split_task_config.filename1,
            user_id=config.user_id,
            measuring_site_id=config.measuring_site_id,
            device_id=config.device_id,
            timelines=config.timelines_as_dict,
            merge_with_argos_tusd_file=config.split_task_config.filename2,
            import_tracks=import_tracks,
        )

    @classmethod
    def _submit_merge_import_job(
        cls,
        argos_tusd_file: str,
        user_id: int,
        merge_with_argos_tusd_file: str,
        measuring_site_id: int = None,
        device_id: typing.Optional[int] = None,
        import_tracks: bool = True,
        **kwargs,
    ) -> str:
        return cls._submit_import_job(
            argos_tusd_file,
            user_id,
            measuring_site_id=measuring_site_id,
            device_id=device_id,
            merge_with_argos_tusd_file=merge_with_argos_tusd_file,
            import_tracks=import_tracks,
        )

    @classmethod
    def _submit_update_job(
        cls,
        measurement: ArgosMeasurement,
        user_id: int,
        force_old_counting: bool = False,
        **kwargs,
    ) -> str:
        command = [
            "updateargosmeasurement",
            str(measurement.id),
            "--user-id",
            str(user_id),
        ]

        if force_old_counting:
            command.append("--force-old-counting")

        return cls._run_command(command)

    @classmethod
    def _run_subprocess_command(cls, command):
        env = os.environ.copy()
        env[cls._JOB_ID_ENV] = str(uuid.uuid4())
        process = subprocess.Popen(["python", "manage.py"] + command, env=env)
        cls._write_pid_to_cache(process.pid, env[cls._JOB_ID_ENV])
        return env[cls._JOB_ID_ENV]

    @classmethod
    def _run_command_eager(cls, command):
        os.environ[cls._JOB_ID_ENV] = str(uuid.uuid4())
        call_command(*command)
        return os.environ[cls._JOB_ID_ENV]

    @classmethod
    def _run_command(cls, command: typing.List) -> str:
        if settings.SUBPROCESS_JOB_EXECUTOR_ALWAYS_EAGER:
            return cls._run_command_eager(command)
        return cls._run_subprocess_command(command)

    @classmethod
    def _write_pid_to_cache(cls, pid: int, task_id: str) -> None:
        cache.set(
            cls._CACHE_TASK_ID_PID_TMPL.format(task_id=task_id), pid, timeout=3600 * 24
        )

    @classmethod
    def _read_pid_from_cache(cls, task_id: str) -> int:
        return cache.get(cls._CACHE_TASK_ID_PID_TMPL.format(task_id=task_id), None)


def get_argos_import_and_count_job_executor(name=None):
    if "." in name:
        mod_name, klass_name = name.rsplit(".", 1)
        try:
            mod = import_module(mod_name)
        except ImportError as e:
            raise ArgosImportAndCountUnknownJobControllerException(
                'Error importing job executor module %s: "%s"' % (mod_name, e)
            )
    else:
        mod_name = __name__
        mod = sys.modules[__name__]
        klass_name = name

    try:
        klass = getattr(mod, klass_name)
    except AttributeError:
        raise ArgosImportAndCountUnknownJobControllerException(
            'Module "%s" does not define a "%s" class' % (mod_name, klass_name)
        )
    return klass()


def get_default_argos_import_and_count_job_executor() -> (
    BaseArgosImportAndCountJobController
):
    try:
        return get_argos_import_and_count_job_executor(
            getattr(
                settings,
                "DEFAULT_JOB_EXECUTOR",
                "measuring.jobs.CeleryTaskArgosImportAndCountJobController",
            )
        )
    except ArgosImportAndCountUnknownJobControllerException as e:
        raise ImproperlyConfigured(e)


# noinspection PyUnusedLocal
@receiver(user_task_cancel)
def user_task_stopped_receiver(sender, **kwargs):
    uts: typing.Optional[UserTaskStatus] = kwargs.get("status", None)
    if uts:
        if uts.parent:
            uts = uts.parent
        job_executor = get_default_argos_import_and_count_job_executor()
        job_executor.terminate(uts.task_id, "Terminated by user request.")
