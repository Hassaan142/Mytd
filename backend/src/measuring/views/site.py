# -*- coding: utf-8 -*-
import logging

from django.contrib.postgres.aggregates import ArrayAgg
from django.db import transaction
from django.db.models import Count, Q, Value
from drf_yasg.utils import swagger_auto_schema
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.parsers import FileUploadParser
from rest_framework.response import Response

from accounts.permissions import IsAuthenticatedUser, IsSuperUser
from measuring.jobs import get_default_argos_import_and_count_job_executor
from measuring.models import MeasuringSite
from measuring.serializers import (
    CopyMeasuringSiteSerializer,
    MeasurementFilesUploadSerializer,
    MeasurementFileUploadSerializer,
    MeasurementMergeFilesUploadSerializer,
    MeasurementSplitFilesUploadSerializer,
    MeasuringSiteSerializer,
    TaskIdSerializer,
)
from measuring.tasks import (
    ImportMeasurementUserTaskStatusCache,
    delete_measuring_site,
    download_measuring_site_static_map,
)
from measuring.views.base import MeasuringViewSet

logger = logging.getLogger(__name__)


class MeasuringSiteViewSet(MeasuringViewSet):
    """
    API endpoint that allows measuring sites to be viewed or edited.

    retrieve:
    Return the given measuring site.

    list:
    Return a list of all the existing measuring sites.

    create:
    Create a new measuring site instance.

    delete:
    Delete an existing measuring site instance.

    partial_update:
    Change an existing measuring site instance.

    update:
    Update an existing measuring site instance.

    upload:
    Create a new measurement from file.

    upload_argos:
    Create a new ARGOS measurement from file.
    """

    permission_classes = (IsAuthenticatedUser,)
    queryset = MeasuringSite.objects.exclude(is_being_deleted=True)
    serializer_class = MeasuringSiteSerializer
    filterset_fields = ["measurements"]

    def get_serializer(self, *args, **kwargs):
        if self.action.startswith("upload"):
            return None

        serializer = super().get_serializer(*args, **kwargs)

        if hasattr(serializer, "child"):  # self.action == 'list' not working in swagger
            serializer.child.fields["amountMeasurements"] = serializers.IntegerField(
                read_only=True
            )

        elif self.action in (
            "retrieve",
            "update",
            "partial_update",
        ):
            serializer.fields["measurements"] = serializers.HyperlinkedRelatedField(
                view_name="measuring:measurement-detail", many=True, read_only=True
            )

        return serializer

    def get_queryset(self):
        queryset = super().get_queryset()

        if getattr(self, "swagger_fake_view", False):
            return queryset

        if self.action in ("retrieve", "list"):
            queryset = queryset.annotate(
                amountMeasurements=Count("measurements"),
                instrument_types=ArrayAgg(
                    "measurements__instrument_type",
                    distinct=True,
                    filter=Q(measurements__instrument_type__isnull=False),
                    default=Value([]),
                ),
            ).select_related("owner")
        return queryset

    @action(
        detail=True,
        methods=["post"],
        url_path="upload",
        parser_classes=(FileUploadParser,),
        permission_classes=([IsAuthenticatedUser]),
    )
    def upload(self, request, pk):
        file_obj = request.data.get("file", None)
        if not file_obj:
            return Response(status=status.HTTP_400_BAD_REQUEST)

        # TODO: auto detect the instrument type for the file
        file_obj.close()
        return Response(status=status.HTTP_201_CREATED)

    @swagger_auto_schema(
        request_body=MeasurementFileUploadSerializer, responses={202: TaskIdSerializer}
    )
    @action(
        detail=True,
        methods=["post"],
        url_path="upload/argos",
        url_name="upload-argos",
        permission_classes=([IsAuthenticatedUser]),
    )
    def upload_argos(self, request, pk):
        return self._run_argos_import_job(pk, MeasurementFileUploadSerializer)

    @swagger_auto_schema(
        # request_body=MeasurementFileUploadSerializer,
        # responses={202: TaskIdSerializer}
    )
    @action(
        detail=True,
        methods=["post"],
        url_path="upload/argos/split",
        url_name="split-upload-argos",
        permission_classes=([IsAuthenticatedUser]),
    )
    def split_upload_argos(self, request, pk):
        return self._run_argos_import_job(pk, MeasurementSplitFilesUploadSerializer)

    @swagger_auto_schema(
        auto_schema=None
    )  # see https://github.com/axnsan12/drf-yasg/issues/503
    @action(
        detail=True,
        methods=["post"],
        url_path="upload/argos/batch",
        url_name="batch-upload-argos",
        permission_classes=([IsSuperUser]),
    )
    def batch_upload_argos(self, request, pk):
        return self._run_argos_batch_import_job(pk, MeasurementFilesUploadSerializer)

    # Multi-upload and merge endpoint for files
    # that have already been uploaded via the tus server
    @swagger_auto_schema(
        auto_schema=None
    )  # see https://github.com/axnsan12/drf-yasg/issues/503
    @action(
        detail=True,
        methods=["post"],
        url_path="upload/argos/merge",
        url_name="merge-upload-argos",
        permission_classes=([IsAuthenticatedUser]),
    )
    def merge_uploaded_argos(self, request, pk):
        return self._run_argos_import_job(pk, MeasurementMergeFilesUploadSerializer)

    @swagger_auto_schema(
        auto_schema=None
    )  # see https://github.com/axnsan12/drf-yasg/issues/503
    @action(
        detail=True,
        methods=["post"],
        url_path="duplicate",
        url_name="duplicate-measuring-site",
        permission_classes=([IsSuperUser]),
    )
    @transaction.atomic
    def duplicate_site(self, request, pk):
        measuring_site = self.get_object()
        serializer = CopyMeasuringSiteSerializer(
            instance=measuring_site,
            data=request.data,
            context=self.get_serializer_context(),
        )

        serializer.is_valid(raise_exception=True)
        new_measuring_site = measuring_site.duplicate(
            serializer.validated_data.get("owner")
        )

        serializer = MeasuringSiteSerializer(
            instance=new_measuring_site, context=self.get_serializer_context()
        )
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def destroy(self, request, *args, **kwargs):
        return self.perform_delayed_destroy(delete_measuring_site)

    def perform_update(self, serializer):
        instance = self.get_object()
        coordinates_before_save = instance.coordinates
        instance = serializer.save()
        if not instance.static_map or coordinates_before_save != instance.coordinates:
            download_measuring_site_static_map.delay(instance.pk)

    def _run_argos_import_job(self, pk, serializer_class):
        serializer = serializer_class(data=self.request.data)
        serializer.is_valid(raise_exception=True)
        task_id = self._run_cached_argos_import_job(pk, **serializer.validated_data)
        return Response({"task_id": task_id}, status=status.HTTP_202_ACCEPTED)

    def _run_argos_batch_import_job(self, pk, serializer_class):
        serializer = serializer_class(data=self.request.data)
        serializer.is_valid(raise_exception=True)

        task_ids = [
            self._run_cached_argos_import_job(
                pk,
                argos_tusd_file=tusd_file,
                import_tracks=serializer.validated_data["import_tracks"],
            )
            for tusd_file in serializer.validated_data["argos_tusd_files"]
        ]
        return Response(
            {"task_ids": task_ids},
            status=status.HTTP_202_ACCEPTED,
        )

    def _run_cached_argos_import_job(self, pk, **data):
        task_cache = ImportMeasurementUserTaskStatusCache(
            "".join(
                [
                    data["argos_tusd_file"] or "",
                    data.get("merge_with_argos_tusd_file", None) or "",
                ]
            )
        )
        task_id = task_cache.get()
        if task_id:
            return task_id

        argos_import_and_count_job_executor = (
            get_default_argos_import_and_count_job_executor()
        )
        task_id = argos_import_and_count_job_executor.submit_import_job(
            **data, user_id=self.request.user.id, measuring_site_id=pk
        )

        task_cache.set(task_id)
        return task_id
