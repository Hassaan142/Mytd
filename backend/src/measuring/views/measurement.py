# -*- coding: utf-8 -*-
import collections
import datetime
import json
import logging
import os.path
import tempfile
import time
import typing
from abc import ABCMeta, abstractmethod

import pandas as pd
import pytz
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Min, Q
from django.http import HttpResponse, StreamingHttpResponse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from drf_yasg.utils import no_body, swagger_auto_schema
from rest_framework import mixins, serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import LimitOffsetPagination
from rest_framework.parsers import FileUploadParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet, ModelViewSet

from accounts.permissions import IsAuthenticatedUser, IsSuperUser
from configurations.models import Configuration
from measuring.analysis import MeasurementDataAnalysisQuerySet
from measuring.configuration.exceptions import MeasuringInstrumentArgosMissingProvision
from measuring.data.serializers import (
    ArgosAnalysisTrackObjectGETQuerySerializer,
    ArgosAnalysisTrackObjectSerializer,
)
from measuring.exceptions import (
    ArgosMeasurementMergeDataSetsMeasurementTimesNotMatch,
    MeasurementCreateDataSetMeasuringInstrumentAlreadyExistsException,
    MeasurementUploadAlreadyExistsException,
    MeasuringInstrumentActivationMissingError,
    MeasuringInstrumentFlatRateExpiredError,
    MeasuringInstrumentFlatRateExpiredQuotaExceededError,
    MeasuringInstrumentFlatRateNotStartedYetError,
    MeasuringInstrumentFlatRateNotStartedYetQuotaExceededError,
    MeasuringInstrumentQuotaExceededError,
)
from measuring.export.csv import (
    MeasurementExcelCsvExporterFactory,
    MeasurementLisaCsvExporterFactory,
    MeasurementUnixCsvExporterFactory,
    MeasurementUnixCsvWithMetaExporterFactory,
)
from measuring.filters import MeasurementFilter
from measuring.importing.base import ParserError
from measuring.jobs import get_default_argos_import_and_count_job_executor
from measuring.models import (
    AirGreenMeasurement,
    ArgosMeasurement,
    ArgosMeasurementDataSet,
    ArgosMeasurementUpload,
    FailedMeasurementUpload,
    Measurement,
    MeasuringSite,
)
from measuring.reporting.reporter.exceptions import EmptyPdfReportException
from measuring.serializers import (
    AirGreenMeasurementSerializer,
    ArgosMeasurementDataSetSerializer,
    ArgosMeasurementInferPortlinesRequestSerializer,
    ArgosMeasurementInferPortLinesResponseSerializer,
    ArgosMeasurementSerializer,
    ArgosMeasurementUploadSerializer,
    CopyMeasurementSerializer,
    CreateArgosMeasurementWithRandomDataSerializer,
    FailedMeasurementUploadSerializer,
    MeasurementDataGETQuerySerializer,
    MeasurementSerializer,
    PedestrianIntermediateStationsGETQuerySerializer,
    VerifyFileEnvelopeRequestSerializer,
    VerifyFileEnvelopeResponseSerializer,
)
from measuring.tasks import (
    UpdateMeasurementDataSetUserTaskStatusCache,
    delete_measurement,
)
from measuring.utils.argos.port_lines import ArgosPortLines
from measuring.utils.datastructures import (
    MeasuringObjectMultiDirection,
    MeasuringObjectVehicleClass,
)
from measuring.views.base import MeasuringViewSet
from reporting.serializers import PdfReportSerializer, XlsReportSerializer
from utils.drf.exceptions import Conflict, ConflictWithExtraData
from utils.drf.parsers import RandomFilenameImageFileUploadParser
from utils.drf.serializers import serializer_class_factory
from utils.export import CsvDataRowsExporter
from utils.io import iterable_to_stream
from utils.pandas import replace_df_nan
from utils.tusd import open_tusd_file

logger = logging.getLogger(__name__)


class MeasurementViewSetABC(MeasuringViewSet, metaclass=ABCMeta):
    permission_classes = (IsAuthenticatedUser,)

    @property
    @abstractmethod
    def data_set_related_name(self):
        return "data_sets"

    def get_queryset(self):
        queryset = super().get_queryset()
        return (
            queryset.annotate(data_start=Min("data_sets__data_start"))
            .prefetch_related(f"{self.data_set_related_name}__measuring_instrument")
            .select_related("measuring_site", "owner")
            .order_by("-data_start")
            # This removes measurement with no data sets or no start date
            # .distinct("data_sets__data_start", "id")
        )

    def get_permissions(self):
        if self.action in ("create",):
            return [IsSuperUser()]
        return [permission_class() for permission_class in self.permission_classes]

    def get_serializer(self, *args, **kwargs):
        if self.action.startswith("upload"):
            return None

        serializer = super().get_serializer(*args, **kwargs)

        if hasattr(serializer, "child"):  # self.action == 'list' not working in swagger
            serializer.child.fields.pop("data_sets")

        if self.action in (
            "create",
            "update",
            "partial_update",
        ):
            # ensure a non superuser can only assign his own `measuring.MeasuringSite`
            # and `measuring.MeasuringInstrument` objects
            measuring_site_qs = MeasuringSite.objects.all()

            if not self.request.user.is_superuser:
                kwargs = {"owner": self.request.user.organization}
                measuring_site_qs = measuring_site_qs.filter(**kwargs)
            else:
                # override read_only on "owner" field if user is superuser
                # to allow reassignment of measurements to other organisation
                if "owner" in serializer.fields:
                    serializer.fields["owner"].read_only = False

            if "measuring_site" in serializer.fields:
                serializer.fields["measuring_site"].queryset = measuring_site_qs
            if "measuring_site_id" in serializer.fields:
                serializer.fields["measuring_site_id"].queryset = measuring_site_qs

        return serializer

    def get_serializer_class(self):
        if self.action == "verify_envelope":
            return VerifyFileEnvelopeRequestSerializer
        return super().get_serializer_class()

    def perform_update(self, serializer):
        serializer.save(is_accepted=True)

    # TODO: temporary
    @action(
        detail=False,
        methods=["put"],
        url_path="upload-snapshot",
        parser_classes=(RandomFilenameImageFileUploadParser,),
    )
    def upload_snapshot(self, request):
        file_obj = request.data.get("file", None)
        if not file_obj:
            return Response(status=status.HTTP_400_BAD_REQUEST)
        measurement = self.get_object()
        measurement.snapshot.save(file_obj.name, file_obj, True)
        return Response(status=204)

    def _report(self, request, serializer_class):
        measurement = self.get_object()
        serializer = serializer_class(
            data=request.data, context=self.get_serializer_context()
        )
        del serializer.fields["measurement"]
        serializer.is_valid(raise_exception=True)
        create_kwargs = {
            "creator": self.request.user,
            "measurement": measurement,
            "owner": self.request.user.organization,
        }
        serializer.save(**create_kwargs)
        headers = self.get_success_headers(serializer.data)
        return Response(
            serializer.data, status=status.HTTP_201_CREATED, headers=headers
        )

    @action(
        detail=True,
        methods=["post"],
        url_path="report/pdf",
        url_name="report-pdf",
    )
    def report_pdf(self, request, pk=None):
        try:
            return self._report(request, PdfReportSerializer)
        except EmptyPdfReportException:
            return Response(status=status.HTTP_204_NO_CONTENT)

    @action(
        detail=True,
        methods=["post"],
        url_path="report/xls",
        url_name="report-xls",
    )
    def report_xls(self, request, pk=None):
        return self._report(request, XlsReportSerializer)

    def destroy(self, request, *args, **kwargs):
        return self.perform_delayed_destroy(delete_measurement)

    @action(
        detail=True,
        methods=["post"],
        url_path="duplicate",
        url_name="duplicate",
        permission_classes=([IsSuperUser]),
    )
    @transaction.atomic
    def duplicate(self, request, pk):
        argos_measurement = self.get_object()
        measurement = argos_measurement.base_ptr
        serializer = CopyMeasurementSerializer(
            instance=measurement,
            data=request.data,
            context=self.get_serializer_context(),
        )

        serializer.is_valid(raise_exception=True)
        new_measurement = measurement.duplicate(serializer.validated_data.get("owner"))

        serializer = MeasurementSerializer(
            instance=new_measurement, context=self.get_serializer_context()
        )

        return Response(serializer.data, status=status.HTTP_201_CREATED)


class MeasurementPagination(LimitOffsetPagination):
    max_limit = 50
    min_offset = 0
    max_offset = 50


class MeasurementViewSet(MeasurementViewSetABC):
    """
    API endpoint that allows measurements of any instrument type to be viewed or edited.

    list:
    Return a list of all the existing measurements.

    """

    queryset = Measurement.objects.exclude(is_being_deleted=True).order_by(
        "-created_at"
    )
    serializer_class = MeasurementSerializer
    http_method_names = ["get", "head", "put", "options", "trace"]
    data_set_related_name = "data_sets"
    pagination_class = LimitOffsetPagination
    filterset_class = MeasurementFilter
    ordering_fields = ["data_start", "measuring_site__name"]

    def get_object(self):
        obj = super().get_object()
        return getattr(obj, obj.instrument_type)

    @action(
        detail=True,
        methods=["get"],
        url_path="csv-export",
        url_name="csv-export",
        # Crucial, because
        # utils.drf.filter_backends.CamelCaseToSnakeCaseFilterBackend
        # does not support list values like the ones in vehicleClasses
        filterset_class=None,
    )
    def csv_export(self, request, pk=None):
        return self._csv_export(
            exporter_factory=MeasurementUnixCsvExporterFactory(self.get_object()),
            request=request,
            pk=pk,
        )

    @action(
        detail=True,
        methods=["get"],
        url_path="default-w-intermediate-stations-csv-export",
        url_name="default-w-intermediate-stations-csv-export",
        filterset_class=None,
    )
    def csv_export_with_intermediate_stations(self, request, pk=None):
        return self._csv_export(
            exporter_factory=MeasurementUnixCsvExporterFactory(
                self.get_object(), include_intermediate_stations=True
            ),
            request=request,
            pk=pk,
        )

    @action(
        detail=True,
        methods=["get"],
        url_path="default-w-meta-csv-export",
        url_name="default-w-meta-csv-export",
        # Crucial, because
        # utils.drf.filter_backends.CamelCaseToSnakeCaseFilterBackend
        # does not support list values like the ones in vehicleClasses
        filterset_class=None,
    )
    def csv_export_with_meta(self, request, pk=None):
        return self._csv_export(
            exporter_factory=MeasurementUnixCsvWithMetaExporterFactory(
                self.get_object()
            ),
            request=request,
            pk=pk,
        )

    @action(
        detail=True,
        methods=["get"],
        url_path="excel-csv-export",
        url_name="excel-csv-export",
        # Crucial, because
        # utils.drf.filter_backends.CamelCaseToSnakeCaseFilterBackend
        # does not support list values like the ones in vehicleClasses
        filterset_class=None,
    )
    def excel_csv_export(self, request, pk=None):
        return self._csv_export(
            exporter_factory=MeasurementExcelCsvExporterFactory(
                self.get_object(),
            ),
            request=request,
            pk=pk,
        )

    @action(
        detail=True,
        methods=["get"],
        url_path="lisa-csv-export",
        url_name="lisa-csv-export",
        # Crucial, because
        # utils.drf.filter_backends.CamelCaseToSnakeCaseFilterBackend
        # does not support list values like the ones in vehicleClasses
        filterset_class=None,
    )
    def lisa_csv_export(self, request, pk=None):
        user_configuration = self.request.user.get_configuration()
        available_individual_vehicle_groups = user_configuration.vehicle_groups

        return self._csv_export(
            exporter_factory=MeasurementLisaCsvExporterFactory(
                self.get_object(),
                available_individual_vehicle_groups,
            ),
            request=request,
            pk=pk,
            codec="cp1252",
        )

    def _csv_export(
        self,
        exporter_factory: typing.Union[
            MeasurementUnixCsvExporterFactory,
            MeasurementUnixCsvWithMetaExporterFactory,
            MeasurementExcelCsvExporterFactory,
            MeasurementLisaCsvExporterFactory,
        ],
        request,
        pk=None,
        codec=None,
        **csv_kwargs,
    ):
        query_serializer = MeasurementDataGETQuerySerializer(
            query_params=request.query_params
        )
        query_serializer.is_valid(raise_exception=True)

        validated_data = query_serializer.validated_data
        vehicle_classes = validated_data.get("vehicle_classes", [])

        codec = codec or "utf-8"
        measurement = exporter_factory.measurement
        exporter: CsvDataRowsExporter = exporter_factory.get_csv_exporter(
            vehicle_classes, **csv_kwargs
        )
        formatted_time_str = ""
        if measurement.data_start:
            formatted_time_str = f"{measurement.data_start.strftime('%Y%m%d')}"
        filename = f"{measurement.measuring_site}_{formatted_time_str}"
        stream = iterable_to_stream(iter(exporter))

        # Random component (time.time()) in FQN is crucial to bypass CDN caching
        fqn = (
            f"measurements/{measurement.uuid}/exports/csv/{int(time.time())}/"
            f"{filename}.{exporter.file_suffix}"
        )
        # Unfortunately, we cannot stream files to S3. Both django-storages and
        # S3boto require a seekable IO Stream. We need to bypass using a temporary
        # file in the file system :(
        with tempfile.TemporaryFile() as fp:
            content = stream.read()
            if codec != "utf-8":
                content = content.decode("utf-8").encode(codec)
            fp.write(content)
            fp.seek(0)
            default_storage.save(fqn, fp)

        return Response(
            {"file_url": request.build_absolute_uri(default_storage.url(fqn))},
            status=status.HTTP_200_OK,
        )

    # noinspection PyTypeChecker
    @swagger_auto_schema(
        request_body=VerifyFileEnvelopeRequestSerializer,
        responses={200: VerifyFileEnvelopeResponseSerializer},
    )
    @action(
        detail=False,
        methods=["put"],
        url_path="verify-envelope",
        url_name="verify-envelope",
    )
    def verify_envelope(self, request):
        request_serializer: VerifyFileEnvelopeRequestSerializer = self.get_serializer(
            data=request.data
        )
        request_serializer.is_valid(raise_exception=True)
        file_ids = request_serializer.validated_data.get("file_ids")
        error_code = exception = error_kwargs = None

        validity_result = []
        try:
            for file_id in file_ids:
                with open_tusd_file(file_id) as tusd_file:
                    (
                        measurement_file_obj,
                        measuring_instrument,
                    ) = ArgosMeasurementDataSet.objects.verify_file_validity(
                        tusd_file, self.request.user
                    )
                    validity_result.append(
                        {
                            "envelope": measurement_file_obj.envelope.without_key,
                            "instrument": measuring_instrument,
                        }
                    )
        # Should keep in sync with exception handling in
        #   measuring.tasks._task_handle_measurement_progressible_import_from_uploaded_files

        except MeasuringInstrumentActivationMissingError as exc:
            logger.debug(exc)
            error_code = "instrument_activation_missing"
            exception = exc
        except MeasuringInstrumentArgosMissingProvision as exc:
            logger.debug(exc)
            error_code = "not_provisioned_yet"
            exception = exc
        except MeasuringInstrumentQuotaExceededError as exc:
            logger.debug(exc)
            error_code = "instrument_quota_exceeded"
            exception = exc
        except MeasuringInstrumentFlatRateExpiredError as exc:
            logger.debug(exc)
            error_code = "instrument_flat_rate_expired"
            exception = exc
        except MeasuringInstrumentFlatRateNotStartedYetError as exc:
            logger.debug(exc)
            error_code = "instrument_flat_rate_not_started_yet"
            exception = exc
        except MeasuringInstrumentFlatRateExpiredQuotaExceededError as exc:
            logger.debug(exc)
            error_code = "instrument_flat_rate_expired_quota_exceeded"
            exception = exc
        except MeasuringInstrumentFlatRateNotStartedYetQuotaExceededError as exc:
            logger.debug(exc)
            error_code = "instrument_flat_rate_not_started_yet_quota_exceeded"
            exception = exc
        except MeasurementUploadAlreadyExistsException as exc:
            logger.debug(exc)
            error_code = "upload_already_exists"
            exception = exc
            error_kwargs = dict(
                measurement_id=exc.measurement_id,
                measurement_type="argos",
            )
        except ArgosMeasurementMergeDataSetsMeasurementTimesNotMatch as exc:
            logger.debug(exc)
            error_code = "periods_not_match"
            exception = exc
        except MeasurementCreateDataSetMeasuringInstrumentAlreadyExistsException as exc:
            logger.debug(exc)
            error_code = "instrument_exists"
            exception = exc
        except ParserError as exc:
            logger.debug(exc)
            raise ValidationError(exc, code="invalid_file")

        if error_code and exception:
            raise ConflictWithExtraData(error_kwargs, exception, error_code)

        # noinspection PyUnboundLocalVariable
        response_serializer = VerifyFileEnvelopeResponseSerializer(
            {"data": validity_result}, context=self.get_serializer_context()
        )

        return Response(response_serializer.data, status=status.HTTP_200_OK)


class ArgosMeasurementViewSet(MeasurementViewSetABC):
    """
    API endpoint that allows measurements to be viewed or edited.

    retrieve:
    Return the given measurement.

    list:
    Return a list of all the existing measurements.

    create:
    Create a new measurement instance.

    delete:
    Delete an existing measurement instance.

    partial_update:
    Change an existing measurement instance.

    update:
    Update an existing measurement instance.

    upload-snapshot:
    Upload snapshot for measurement instance.

    data:
    Return aggregated data for measurement

    update-data:
    Update stale data.
    """

    queryset = ArgosMeasurement.objects.exclude(is_being_deleted=True)
    serializer_class = ArgosMeasurementSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options", "trace"]
    data_set_related_name = "argos_data_sets"

    def get_serializer_class(self):
        if self.action == "create":
            return CreateArgosMeasurementWithRandomDataSerializer
        if self.action == "infer_port_lines":
            return ArgosMeasurementInferPortlinesRequestSerializer
        if self.action == "list":
            return serializer_class_factory(
                ArgosMeasurementSerializer,
                "List",
                exclude=["update_data_task_id", "od_matrix"],
            )
        return super().get_serializer_class()

    def get_serializer(self, *args, **kwargs):
        serializer = super().get_serializer(*args, **kwargs)
        instance_serializer = (
            serializer.child if hasattr(serializer, "child") else serializer
        )

        if (
            instance_serializer
            and "od_matrix" in instance_serializer.fields
            and instance_serializer.instance
            and not instance_serializer.instance.is_merge
        ):
            instance_serializer.fields.pop("od_matrix")

        if (
            not self.request.user.is_superuser
            and "data_sets" in instance_serializer.fields
        ):
            instance_serializer.fields["data_sets"].child.fields.pop("upload")

        return serializer

    def destroy(self, request, *args, **kwargs):
        measurement: ArgosMeasurement = self.get_object()
        if not measurement.can_be_deleted:
            raise Conflict(
                "Unfinished or endless streamed measurements cannot be deleted"
            )
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=["get"])
    def data(self, request, pk=None):
        data = self._get_measurement_data(request)
        return Response(data["all"], status=status.HTTP_200_OK)

    @action(detail=True, methods=["get"], url_path="data/detailed")
    def data_detailed(self, request, pk=None):
        data = self._get_measurement_data(
            request, vehicle_types=["vehicles", "bicycles", "pedestrians"]
        )
        return Response(data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["get"], url_path="data/samples")
    def data_samples(self, request, pk=None):
        data = self._get_measurement_data(request, samples_only=True)
        return Response(
            data.get("all", {}).get("samples", []), status=status.HTTP_200_OK
        )

    @action(
        detail=True,
        methods=["get"],
        url_path="data/pedestrian-intermediate-stations",
    )
    def data_pedestrian_intermediate_stations(self, request, pk=None):
        data = self._get_pedestrian_intermediate_station_data(request)
        return Response(data, status=status.HTTP_200_OK)

    @action(
        detail=False,
        methods=["post"],
        url_path="upload",
        url_name="upload",
        parser_classes=(FileUploadParser,),
        permission_classes=([IsAuthenticatedUser]),
    )
    def upload(self, request):
        file_obj = request.data.get("file", None)
        if not file_obj:
            return Response(status=status.HTTP_400_BAD_REQUEST)

        data = {"already_existed": False}
        try:
            obj = ArgosMeasurementUpload.objects.create_from_file(
                file_obj, creator=self.request.user
            )
        except ParserError as exc:
            logger.debug(exc)
            raise ValidationError(exc, code="invalid_file")
        except MeasuringInstrumentActivationMissingError as exc:
            logger.debug(exc)
            raise ValidationError(exc, code="instrument_activation_missing")
        except MeasurementUploadAlreadyExistsException as exc:
            logger.debug(exc)
            obj = exc.upload
            data["already_existed"] = True
            response_status = status.HTTP_200_OK
        else:
            response_status = status.HTTP_201_CREATED
        finally:
            file_obj.close()

        data.update(
            ArgosMeasurementUploadSerializer(
                instance=obj, context=self.get_serializer_context()
            ).data
        )
        return Response(data, status=response_status)

    class UpdateDataInputSerializer(serializers.Serializer):
        force_old_counting = serializers.BooleanField(required=False)

    @swagger_auto_schema(request_body=no_body)
    @action(
        detail=True, methods=["post"], url_path="update-data", url_name="update-data"
    )
    def update_data(self, request, pk=None):
        instance: ArgosMeasurement = self.get_object()

        serializer = self.UpdateDataInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if not instance.directions_valid:
            raise ValidationError(
                _("Directions not valid. Please update first."),
                code="invalid_directions",
            )
        if not instance.is_merge_valid:
            raise ValidationError(
                _("Merge status is not valid. Please update first."),
                code="invalid_merge_status",
            )
        if instance.argos_data_sets.filter(is_endless=True).exists():
            raise ValidationError(
                _("Live-streamed measurement data cannot be recounted."),
                code="cannot_count_live_measurement_data",
            )
        if not instance.can_be_recounted:
            raise ValidationError(
                _(
                    "recounting period for this measurement has expired, data cannot be"
                    " recounted."
                ),
                code="cannot_count_expired_measurement_data",
            )

        force_old_counting = serializer.validated_data.get("force_old_counting", None)
        argos_import_and_count_job_executor = (
            get_default_argos_import_and_count_job_executor()
        )
        task_id = argos_import_and_count_job_executor.submit_update_job(
            instance, self.request.user.id, force_old_counting
        )

        return Response(
            {"task_id": task_id, "measurement": self.get_serializer(instance).data},
            status=status.HTTP_202_ACCEPTED,
        )

    @action(
        methods=["post"],
        detail=True,
        url_path="infer-port-lines",
        url_name="get-orthogonal-port-lines",
    )
    def infer_port_lines(self, request, pk=None):
        request_serializer = self.get_serializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)

        distance_line = request_serializer.validated_data.get("distance_line")
        measurement_instance: ArgosMeasurement = self.get_object()
        data_set_instance: ArgosMeasurementDataSet = measurement_instance.data_set

        create_distance_lines_kwargs = dict(
            distance_line=distance_line,
            image_shape=(
                data_set_instance.snapshot_width,
                data_set_instance.snapshot_height,
            ),
            pitch_angle=data_set_instance.instrument_config_pitch_angle,
        )
        if data_set_instance.port_lines and len(data_set_instance.port_lines) > 1:
            create_distance_lines_kwargs["names"] = tuple(
                [str(pl.name) for pl in data_set_instance.port_lines[:2]],
            )
        port_lines = ArgosPortLines.create_from_distance_line(
            **create_distance_lines_kwargs
        )
        response_serializer = ArgosMeasurementInferPortLinesResponseSerializer(
            dict(port_lines=port_lines)
        )

        return Response(response_serializer.data, status=status.HTTP_200_OK)

    def _process_measurement_data_get_serializer(
        self,
        serializer: (
            MeasurementDataGETQuerySerializer
            | PedestrianIntermediateStationsGETQuerySerializer
        ),
    ) -> tuple[ArgosMeasurement, datetime.datetime, datetime.datetime]:
        serializer.is_valid(raise_exception=True)
        measurement = self.get_object()
        if not measurement.directions and not measurement.directions_pedestrians_cls:
            raise ValidationError(
                _("Please provide directions first."), code="no_directions"
            )

        # preparation
        start = serializer.validated_data.get("start", None) or measurement.data_start
        end = serializer.validated_data.get("end", None) or measurement.data_end

        if (
            start is not None
            and measurement.data_start is not None
            and start < measurement.data_start
        ):
            start = measurement.data_start
        if (
            end is not None
            and measurement.data_end is not None
            and end > measurement.data_end
        ):
            end = measurement.data_end

        # Endless measurements should start from current time
        if end is None and measurement.data_set.is_endless:
            end = timezone.now()

        seven_days = datetime.timedelta(days=7)
        if end is not None and start is not None and (end - start) > seven_days:
            start = end - seven_days

        return measurement, start, end

    def _get_measurement_data(
        self,
        request: Request,
        vehicle_types: typing.Sequence[
            typing.Literal["all", "vehicles", "bicycles", "pedestrians"]
        ] = None,
        samples_only=False,
    ):
        serializer = MeasurementDataGETQuerySerializer(
            query_params=request.query_params
        )
        measurement, start, end = self._process_measurement_data_get_serializer(
            serializer=serializer
        )
        freq = serializer.validated_data["freq"]
        vehicle_classes = serializer.validated_data["vehicle_classes"]
        user_configuration = self.request.user.get_configuration()
        speed_intervals = user_configuration.speed_intervals_dict
        speed_metric = user_configuration.speed_metric

        vehicle_classes_by_vehicle_types = {
            "all": vehicle_classes,
            "vehicles": [
                vc
                for vc in vehicle_classes
                if vc
                not in (
                    MeasuringObjectVehicleClass.PEDESTRIAN,
                    MeasuringObjectVehicleClass.BICYCLE,
                )
            ],
            "bicycles": [
                vc
                for vc in vehicle_classes
                if vc == MeasuringObjectVehicleClass.BICYCLE
            ],
            "pedestrians": [
                vc
                for vc in vehicle_classes
                if vc == MeasuringObjectVehicleClass.PEDESTRIAN
            ],
        }

        allow_vehicle_groups_by_vehicle_types = {
            "all": True,
            "vehicles": True,
            "bicycles": False,
            "pedestrians": False,
        }

        ret = {}

        for vehicle_type in vehicle_types or ["all"]:
            vcs = vehicle_classes_by_vehicle_types[vehicle_type]
            if vcs:
                aqs = measurement.analyze(
                    speed_intervals=speed_intervals,
                    percentiles=user_configuration.percentiles,
                    speed_metric=speed_metric,
                    vehicle_groups=(
                        user_configuration.vehicle_groups
                        if allow_vehicle_groups_by_vehicle_types[vehicle_type]
                        else None
                    ),
                ).filter_vehicle_classes(vcs)
                data = self._prepare_aqs_analysis_for_response(
                    analysis_queryset=aqs,
                    measurement=measurement,
                    start=start,
                    end=end,
                    freq=freq,
                    user_configuration=user_configuration,
                    samples_only=samples_only,
                    peak_hours=vehicle_type in {"vehicles", "all"},
                )
                ret[vehicle_type] = data

        return ret

    def _get_pedestrian_intermediate_station_data(self, request: Request):
        serializer = PedestrianIntermediateStationsGETQuerySerializer(
            query_params=request.query_params
        )
        measurement, start, end = self._process_measurement_data_get_serializer(
            serializer=serializer
        )
        analysis_queryset = measurement.analyze().filter_vehicle_classes(
            [MeasuringObjectVehicleClass.PEDESTRIAN]
        )
        if start != measurement.data_start:
            analysis_queryset = analysis_queryset.filter_start_date(start)
        if end != measurement.data_end:
            analysis_queryset = analysis_queryset.filter_end_date(end)

        data = analysis_queryset.query_set.filter(
            pedestrian_stations_ids__isnull=False
        ).values(
            "origin",
            "destination",
            "pedestrian_stations",
        )
        return data

    def _prepare_aqs_analysis_for_response(
        self,
        analysis_queryset: MeasurementDataAnalysisQuerySet,
        measurement: ArgosMeasurement,
        start: datetime.datetime,
        end: datetime.datetime,
        freq: str,
        user_configuration: Configuration,
        samples_only=False,
        peak_hours=False,
    ) -> dict:
        if start != measurement.data_start:
            analysis_queryset = analysis_queryset.filter_start_date(start)
        if end != measurement.data_end:
            analysis_queryset = analysis_queryset.filter_end_date(end)

        tz = timezone.get_current_timezone()
        data = {}

        # samples analysis
        samples_aggregates = (
            ["amount"]
            if samples_only
            else [
                "amount",
                "vmin",
                "vmax",
                "vavg",
                "v_percentiles",
            ]
        )
        total_aggregates = (
            []
            if samples_only
            else [
                "amount",
                "vmin",
                "vmax",
                "vavg",
                "v_percentiles",
                "amount_vehicle_classes",
            ]
        )

        # samples analysis
        df_samples_all = replace_df_nan(
            analysis_queryset.sampled(freq, *samples_aggregates).round(2), nan=None
        )
        samples_index = (
            df_samples_all.index
            if df_samples_all.empty or start is None or end is None
            else pd.date_range(
                pd.Timestamp(start).tz_convert(tz).floor(freq),
                (
                    pd.Timestamp.now(tz)
                    if not end
                    else pd.Timestamp(end).tz_convert(tz)
                ).floor(freq),
                freq=freq,
            )
        )

        if samples_only:
            data["samples"] = [
                (
                    timestamp,
                    (
                        None
                        if timestamp not in df_samples_all.index
                        else df_samples_all.xs(timestamp).to_dict()
                    ),
                )
                for timestamp in samples_index
            ]
            return data

        df_samples_vehicle_class = replace_df_nan(
            analysis_queryset.sampled(
                freq, *samples_aggregates, group_by="vehicle_class"
            ).round(2),
            nan=None,
        )
        df_samples_orig_dest = replace_df_nan(
            analysis_queryset.sampled(
                freq,
                *samples_aggregates,
                group_by=(
                    "origin",
                    "destination",
                ),
            ).round(2),
            nan=None,
        )
        df_samples_orig_wo_dest = df_samples_orig_dest.index.droplevel("destination")

        data["samples"] = [
            (
                timestamp,
                (
                    None
                    if timestamp not in df_samples_all.index
                    else {
                        **df_samples_all.xs(timestamp).to_dict(),
                        "edges": {
                            origin: df_samples_orig_dest.xs(
                                (
                                    timestamp,
                                    origin,
                                ),
                                level=(
                                    "sampled_time",
                                    "origin",
                                ),
                            ).to_dict("index")
                            for origin in df_samples_orig_dest.index.unique(
                                level="origin"
                            )
                            if (timestamp, origin) in df_samples_orig_wo_dest
                        },
                        **df_samples_vehicle_class.xs(
                            timestamp, level="sampled_time"
                        ).to_dict("index"),
                    }
                ),
            )
            for timestamp in samples_index
        ]

        # edges analysis
        odm_aqs = analysis_queryset

        df_odm = odm_aqs.odm(*total_aggregates).round(2)

        data["edges"] = {
            origin: df_odm.xs(origin).to_dict("index")
            for origin in df_odm.index.unique(level="origin")
        }

        # total analysis
        df_total = replace_df_nan(
            analysis_queryset.aggregated(*total_aggregates).round(2), nan=0
        )
        data["total"] = df_total.to_dict()

        if not peak_hours:
            return data

        # peak hours analysis
        df_peak_hours = replace_df_nan(
            analysis_queryset.peak_hour_factor(
                day_times=user_configuration.day_times,
                expand_with=["origin", "destination"],
                sub_totals=True,
                sub_total_values=MeasuringObjectMultiDirection.ALL,
            ).round(2),
            nan=None,
        )
        data["peak_hours"] = collections.defaultdict(
            lambda: collections.defaultdict(lambda: collections.defaultdict(dict))
        )
        for (
            day_time,
            origin,
            destination,
            timestamp,
        ) in df_peak_hours.index.unique():
            value = (
                df_peak_hours.xs(
                    (
                        day_time,
                        origin,
                        destination,
                        timestamp,
                    )
                )
                .loc[["vph_amount", "PHF"]]
                .tolist()
            )

            if origin == MeasuringObjectMultiDirection.ALL:
                data["peak_hours"][day_time]["total"] = value
                data["peak_hours"][day_time]["datetime"] = timestamp.astimezone(tz)
            elif destination == MeasuringObjectMultiDirection.ALL:
                data["peak_hours"][day_time]["edges"][origin]["total"] = value
            else:
                data["peak_hours"][day_time]["edges"][origin][destination] = value

        return data


class ArgosMeasurementNestedDataSetView(
    mixins.UpdateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    GenericViewSet,
):
    """
    API endpoint that allows ARGOS data sets to be listed / retrieved or
    partially updated.

    retrieve:
    Return the given data set for the ARGOS measurement.

    list:
    Return a list of all the existing data sets for the ARGOS measurement.

    update:
    Update a data set instance for the ARGOS measurement.
    """

    permission_classes = (IsAuthenticatedUser,)
    queryset = ArgosMeasurementDataSet.objects.all()
    serializer_class = ArgosMeasurementDataSetSerializer

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.measurement = None

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        if request.method.lower() == "put":
            self.http_method_not_allowed(request, *args, **kwargs)
        task_id = UpdateMeasurementDataSetUserTaskStatusCache(
            self.kwargs["measurement_pk"]
        ).get()
        if task_id:
            raise Conflict(
                _("Can not change data set while update data operation is running")
            )
        return super().update(request, *args, **kwargs)

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        # assure authorization for measuring instrument resource
        self.measurement = ArgosMeasurementViewSet(
            request=self.request,
            action="retrieve",
            lookup_url_kwarg="measurement_pk",
            kwargs={"measurement_pk": self.kwargs["measurement_pk"]},
        ).get_object()

    def get_queryset(self):
        queryset = super().get_queryset()

        if getattr(self, "swagger_fake_view", False):
            return queryset.none()

        queryset = queryset.filter(measurement=self.measurement)

        if not self.request.auth:
            return queryset

        return queryset

    @swagger_auto_schema(
        request_body=no_body,
        responses={200: ArgosAnalysisTrackObjectSerializer(many=True)},
    )
    @action(
        methods=["get"],
        detail=True,
        url_path="get-analysis-tracks",
        url_name="get-analysis-tracks",
    )
    def get_analysis_tracks(self, request: Request, pk=None, measurement_pk=None):
        serializer = ArgosAnalysisTrackObjectGETQuerySerializer(
            query_params=request.query_params
        )
        serializer.is_valid(raise_exception=True)
        dataset: ArgosMeasurementDataSet = self.get_object()

        vehicle_classes = serializer.validated_data.get("vehicle_classes")
        vehicle_classes_filter_expression = Q()
        vehicle_classes_filter_expression |= Q(vehicle_class__in=vehicle_classes)

        start: datetime.datetime = (
            serializer.validated_data.get("start") or dataset.data_start
        )
        end: datetime.datetime = serializer.validated_data.get(
            "end"
        ) or dataset.data_start + datetime.timedelta(minutes=30)

        start = start.astimezone(pytz.UTC)
        end = end.astimezone(pytz.UTC)
        if (end - start) > datetime.timedelta(hours=2):
            end = start + datetime.timedelta(hours=2)

        queryset = dataset.analysis_tracks.filter(
            vehicle_classes_filter_expression,
            start_timestamp__gte=start,
            start_timestamp__lte=end,
        ).values()

        return Response(
            ArgosAnalysisTrackObjectSerializer(
                instance=queryset,
                many=True,
            ).data,
            status=status.HTTP_200_OK,
        )

    @action(
        detail=True,
        methods=["get"],
        url_path="generate-modified-tracking-results-file",
        url_name="generate-modified-tracking-results-file",
        permission_classes=([IsSuperUser]),
    )
    def generate_modified_tracking_results_file(
        self, request: Request, pk=None, measurement_pk=None
    ):
        data_set_instance: ArgosMeasurementDataSet = self.get_object()
        upload: ArgosMeasurementUpload = data_set_instance.argos.upload
        response = StreamingHttpResponse(
            streaming_content=upload.generate_modified_rdp_tracking_results_file(),
            content_type="application/octet-stream",
        )
        response["Content-Disposition"] = (
            f"attachment;filename={os.path.basename(upload.tracking_results_file.name)}"
        )
        return response

    @action(
        detail=True,
        methods=["get"],
        url_path="generate-modified-config-file",
        url_name="generate-modified-config-file",
        permission_classes=([IsSuperUser]),
    )
    def generate_modified_config_file(
        self, request: Request, pk=None, measurement_pk=None
    ):
        data_set_instance: ArgosMeasurementDataSet = self.get_object()
        upload: ArgosMeasurementUpload = data_set_instance.argos.upload
        response = HttpResponse(
            upload.generate_modified_config_file(),
            content_type="application/xml",
        )
        response["Content-Disposition"] = (
            f"attachment;filename={os.path.basename(upload.configuration_file.name)}"
        )
        return response

    @action(
        detail=True,
        methods=["get"],
        url_path="download",
        url_name="generate-modified-argos-file",
        permission_classes=([IsSuperUser]),
    )
    def generate_modified_argos(self, request: Request, pk=None, measurement_pk=None):
        data_set_instance: ArgosMeasurementDataSet = self.get_object()
        upload: ArgosMeasurementUpload = data_set_instance.argos.upload

        name = data_set_instance.argos.upload.name
        if not name:
            name = data_set_instance.measurement.measuring_site.name.replace(
                " ", "_"
            ).replace(",", "")
        time_str = data_set_instance.data_start.strftime("%Y%m%d")

        response = StreamingHttpResponse(
            streaming_content=upload.generate_measurement_file(),
            content_type="application/octet-stream",
        )
        response["Content-Disposition"] = f"attachment;filename={name}_{time_str}.argos"
        return response


class AirGreenMeasurementViewSet(MeasurementViewSetABC):
    """
    retrieve:
    Return the given measurement.

    list:
    Return a list of all the existing measurements.

    create:
    Create a new measurement instance.

    delete:
    Delete an existing measurement instance.

    partial_update:
    Change an existing measurement instance.

    update:
    Update an existing measurement instance.

    upload-snapshot:
    Upload snapshot for measurement instance.

    """

    queryset = AirGreenMeasurement.objects.exclude(is_being_deleted=True)
    serializer_class = AirGreenMeasurementSerializer
    http_method_names = ["get", "patch", "delete", "head", "options", "trace"]
    data_set_related_name = "airgreen_data_sets"


class FailedMeasurementUploadsViewSet(ModelViewSet):
    queryset = FailedMeasurementUpload.objects.filter(resolved=False)
    serializer_class = FailedMeasurementUploadSerializer
    permission_classes = (IsAuthenticatedUser,)
    http_method_names = ["get"]

    @action(detail=True, methods=["GET"], url_path="resolve", url_name="resolve")
    def resolve(self, request: Request, pk=None):
        failed_upload: FailedMeasurementUpload = self.get_object()

        task_status = failed_upload.task_status
        for artifact in task_status.artifacts.all():
            try:
                artifact_data: dict = json.loads(artifact.text)
            except ValueError:
                continue

            if "failed_measurement_upload_id" in artifact_data:
                # Rename the key so it can't be detected as an active error
                artifact_data["failed_measurement_upload_id__resolved"] = artifact_data[
                    "failed_measurement_upload_id"
                ]
                del artifact_data["failed_measurement_upload_id"]
                artifact.text = json.dumps(artifact_data)
                artifact.save(update_fields=["text"])
                break

        failed_upload.resolved = True
        failed_upload.save(update_fields=["resolved"])

        return Response(status=status.HTTP_200_OK)
