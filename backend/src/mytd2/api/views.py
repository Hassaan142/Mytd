# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from django.db.models import Count
from django.http import JsonResponse
from rest_framework import status, serializers
from rest_framework.decorators import (
    api_view,
    permission_classes,
    action,
    authentication_classes,
)
from rest_framework.request import Request
from rest_framework.response import Response
from user_tasks.models import UserTaskStatus
from user_tasks.serializers import StatusSerializer, ArtifactSerializer
from user_tasks.views import StatusViewSet, ArtifactViewSet

from accounts.authentication import (
    JSONWebTokenAuthentication,
    TUSPostFinishAuthentication,
    TusArgosDirectDeviceAuthentication,
)
from accounts.permissions import (
    IsAuthenticatedUser,
    IsAuthenticatedAndProvisionedDevice,
)
from measuring.jobs import get_default_argos_import_and_count_job_executor
from measuring.models import MeasuringInstrument
from measuring.serializers import TaskIdSerializer


def not_found(*args, **kwargs):
    data = {"error": "Not Found (404)"}
    return JsonResponse(data, status=status.HTTP_404_NOT_FOUND)


def permission_denied(*args, **kwargs):
    data = {"error": "Forbidden (403)"}
    return JsonResponse(data, status=status.HTTP_403_FORBIDDEN)


@api_view(["POST"])
@permission_classes([IsAuthenticatedUser | IsAuthenticatedAndProvisionedDevice])
@authentication_classes(
    [
        JSONWebTokenAuthentication,
        TusArgosDirectDeviceAuthentication,
        TUSPostFinishAuthentication,
    ]
)
def tus_hook(request: Request):
    is_post_finish_hook = request.META.get("HTTP_HOOK_NAME") == "post-finish"
    user_is_measuring_instrument = isinstance(request.user, MeasuringInstrument)

    if not is_post_finish_hook or not user_is_measuring_instrument:
        return Response("OK")

    try:
        file_id = request.data.get("upload").get("id")
    except AttributeError:
        return Response(status=status.HTTP_409_CONFLICT)
    measuring_device: MeasuringInstrument = request.user

    argos_import_and_count_job_executor = get_default_argos_import_and_count_job_executor()
    task_id = argos_import_and_count_job_executor.submit_import_job(
        file_id,
        measuring_site_id=None,
        user_id=measuring_device.owner.organization_admin_user_id,
        device_id=measuring_device.id
    )

    return Response(
        TaskIdSerializer(data={"task_id": task_id}).initial_data,
        status=status.HTTP_202_ACCEPTED,
    )


class UserTasksArtifactViewSet(ArtifactViewSet):
    class UserTasksArtifactSerializer(ArtifactSerializer):
        class Meta(ArtifactSerializer.Meta):
            fields = tuple([f for f in ArtifactSerializer.Meta.fields if f != "status"])
            extra_kwargs = {}

    permission_classes = (IsAuthenticatedUser,)
    serializer_class = UserTasksArtifactSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        if not self.request.user.is_superuser:
            qs = qs.filter(status__user=self.request.user)
        return qs


class UserTasksStatusSerializer(StatusSerializer):
    artifacts = UserTasksArtifactViewSet.UserTasksArtifactSerializer(
        many=True, read_only=True
    )
    task_class = serializers.SerializerMethodField()

    class Meta(StatusSerializer.Meta):
        fields = (
            ("task_id", "task_class")
            + StatusSerializer.Meta.fields
            + ("is_container",)
        )

    def get_task_class(self, obj: UserTaskStatus):
        return obj.task_class.split(".")[-1]


class NestedUserTasksStatusSerializer(UserTasksStatusSerializer):
    children = UserTasksStatusSerializer(many=True, read_only=True, source="usertaskstatus_set")

    class Meta(UserTasksStatusSerializer.Meta):
        fields = UserTasksStatusSerializer.Meta.fields + ("children", )


class SuperUserNestedTasksStatusSerializer(NestedUserTasksStatusSerializer):
    organization_name = serializers.CharField(source="user.organization.name")

    class Meta(StatusSerializer.Meta):
        fields = ("organization_name",) + UserTasksStatusSerializer.Meta.fields


class UserTasksStatusViewSet(StatusViewSet):
    def get_serializer_class(self):
        if self.request.user.is_superuser:
            return SuperUserNestedTasksStatusSerializer
        return NestedUserTasksStatusSerializer

    def filter_user_queryset(self, qs):
        if not self.request.user.is_superuser:
            qs = qs.filter(user=self.request.user)
        return qs

    def filter_only_parent(self, qs):
        return qs.filter(parent__isnull=True)

    def get_queryset(self):
        qs = (
            super()
            .get_queryset()
            .prefetch_related(
                "artifacts", "usertaskstatus_set", "usertaskstatus_set__artifacts"
            )
        )

        qs = self.filter_only_parent(qs)

        if self.request.user.is_superuser:
            qs = qs.select_related("user__organization")

        return self.filter_user_queryset(qs)

    @action(
        detail=False,
        methods=["get"],
        url_path="stats",
        url_name="stats",
    )
    def stats(self, request):
        qs = super().get_queryset()
        stats = {
            state_cnt["state"]
            if state_cnt["state"] != UserTaskStatus.IN_PROGRESS
            else "in_progress": state_cnt["cnt"]
            for state_cnt in self.filter_only_parent(self.filter_user_queryset(qs))
            .order_by("state")
            .values("state")
            .annotate(cnt=Count("*"))
        }
        return Response(stats)

    lookup_field = "task_id"
    permission_classes = (IsAuthenticatedUser,)
