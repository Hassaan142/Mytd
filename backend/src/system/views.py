# -*- coding: utf-8 -*-
from __future__ import annotations

import logging
import platform
import socket

import psutil
from django.core.mail import mail_admins
from django.db.models import Count, Q
from django.utils.translation import gettext_lazy as _
from drf_yasg.utils import swagger_auto_schema
from rest_framework import generics, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed, ValidationError
from rest_framework.generics import GenericAPIView
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView
from silk.models import Request

from accounts.permissions import IsAuthenticatedUser, IsSuperUser
from measuring.models import MeasuringInstrument
from system.exceptions import (
    SystemUpdateAllocateException,
    SystemUpdateAllocateInstrumentNotProvisionedYet,
    SystemUpdateAllocateInstrumentTypeDoesNotMatch,
    SystemUpdateAllocateInstrumentVersionDoesNotMatch,
)
from system.models import ArgosRelease, MeasuringInstrumentUpdate, Patch, Update
from system.serializers import (
    AllocateUpdateToMeasuringInstrumentsRequestSerializer,
    ArgosReleaseSerializer,
    PatchSerializer,
    SilkRequestSerializer,
    UpdateSerializer,
)
from system.tasks import sleep as sleep_task
from utils.drf.exceptions import Conflict
from utils.drf.parsers import CamelCaseJSONParser
from utils.drf.views import ModelViewSetExt, PutAsCreateMixin

logger = logging.getLogger(__name__)


class ArgosReleaseViewSet(viewsets.ModelViewSet):
    """
    API endpoint that allows argos releases to be viewed.

    retrieve:
    Return the given argos release.

    list:
    Return a list of all the existing argos releases.
    """

    permission_classes = (IsAuthenticatedUser,)
    queryset = ArgosRelease.objects.all()
    serializer_class = ArgosReleaseSerializer
    http_method_names = ["get"]


class UpdateViewSet(PutAsCreateMixin, ModelViewSetExt):
    """
    API endpoint that allows updates to be created / updated / viewed / deleted.
    """

    permission_classes = (IsSuperUser,)
    queryset = Update.objects.all()
    serializer_class = UpdateSerializer
    parser_classes = [CamelCaseJSONParser, MultiPartParser]
    lookup_field = "version"
    lookup_value_regex = "[^/]+"

    def create(self, request, *args, **kwargs):
        raise MethodNotAllowed("POST")

    def get_queryset(self):
        queryset = super().get_queryset()

        if getattr(self, "swagger_fake_view", False):
            return queryset.none()

        queryset = queryset.annotate(
            num_instruments_allocated=Count("measuring_instruments"),
        )

        return queryset

    @swagger_auto_schema(
        request_body=AllocateUpdateToMeasuringInstrumentsRequestSerializer,
        responses={204: "Allocation successful"},
    )
    @action(
        detail=True,
        methods=["post"],
        url_path="allocate",
        url_name="allocate",
        serializer_class=None,
        permission_classes=([IsSuperUser]),
    )
    def allocate(self, request, *args, **kwargs):
        update: Update = self.get_object()
        try:
            update.allocate()
        except (
            SystemUpdateAllocateException,
            SystemUpdateAllocateInstrumentVersionDoesNotMatch,
            SystemUpdateAllocateInstrumentTypeDoesNotMatch,
            SystemUpdateAllocateInstrumentNotProvisionedYet,
        ) as exc:
            raise Conflict(str(exc))
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(
        detail=True,
        methods=["post"],
        url_path="allocate-for-instruments",
        url_name="allocate-for-instruments",
        serializer_class=None,
        permission_classes=([IsSuperUser]),
    )
    def allocate_for_instruments(self, request, *args, **kwargs):
        update: Update = self.get_object()
        serializer = AllocateUpdateToMeasuringInstrumentsRequestSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        measuring_instruments = MeasuringInstrument.objects.filter(
            serial__in=serializer.validated_data.get("measuring_instrument_ids")
        )

        # Pre-checks to avoid rollbacks and inform the user about ALL conflicts

        # Pre-Check 1: test that none instrument is already allocated to this patch
        conflicting_allocations_serials = list(
            MeasuringInstrumentUpdate.objects.filter(
                update=update, measuring_instrument__in=measuring_instruments
            )
            .select_related("measuring_instrument")
            .only("measuring_instrument__serial")
            .values_list("measuring_instrument__serial", flat=True)
        )
        if conflicting_allocations_serials:
            raise Conflict(
                "An update with this version already exists for measuring"
                " instrument(s)"
                f" {', '.join(serial for serial in conflicting_allocations_serials)}."
            )

        # Pre-Check 2: test that all measuring instruments match the version expression
        not_matching_instruments = [
            measuring_instrument
            for measuring_instrument in measuring_instruments
            if not update.match_measuring_instrument(measuring_instrument)
        ]
        if not_matching_instruments:
            raise ValidationError(
                "Update can not be allocated for measuring instrument(s)"
                f" {', '.join(i.serial for i in not_matching_instruments)}."
                " Instrument version  does not match version expression"
                f" {update.version_expr}."
            )

        for _measuring_instrument in measuring_instruments:
            measuring_instrument: MeasuringInstrument = _measuring_instrument
            try:
                update.allocate_for_instrument(measuring_instrument)
            except (
                SystemUpdateAllocateException,
                SystemUpdateAllocateInstrumentVersionDoesNotMatch,
                SystemUpdateAllocateInstrumentTypeDoesNotMatch,
                SystemUpdateAllocateInstrumentNotProvisionedYet,
            ) as exc:
                raise Conflict(str(exc))
        return Response(status=status.HTTP_204_NO_CONTENT)


class PatchViewSet(ModelViewSetExt):
    """
    API endpoint that allows patches to be created / updated / viewed.

    retrieve:
    Return the given patch.

    list:
    Return a list of all the existing patches.

    create:
    Create a new patch.

    delete:
    Delete an existing patch.

    partial_update:
    Change an existing patch.

    update:
    Update an existing patch.

    allocate:
    Allocate a path to all relevant measuring instruments.
    """

    permission_classes = (IsSuperUser,)
    queryset = Patch.objects.all()
    serializer_class = PatchSerializer

    def get_queryset(self):
        queryset = super().get_queryset()

        if getattr(self, "swagger_fake_view", False):
            return queryset.none()

        queryset = queryset.annotate(
            num_instruments_allocated=Count("measuring_instruments"),
            num_instruments_applied=Count(
                "measuring_instruments",
                filter=Q(measuring_instrument_patch__applied=True),
            ),
        )

        return queryset

    @action(
        detail=True,
        methods=["post"],
        url_path="allocate",
        url_name="allocate",
        serializer_class=None,
        permission_classes=(
            [
                IsSuperUser,
            ]
        ),
    )
    def allocate(self, request, *args, **kwargs):
        patch: Patch = self.get_object()
        patch.allocate()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CeleryMailTestView(GenericAPIView):
    class CeleryMailInputSerializer(serializers.Serializer):
        mail_msg = serializers.CharField(max_length=20, required=True)

    permission_classes = (IsSuperUser,)
    serializer_class = CeleryMailInputSerializer

    def post(self, request=None):
        serializer = self.serializer_class(data=request.data)
        if serializer.is_valid():
            msg = serializer.validated_data["mail_msg"]
            mail_admins("Celery test", f"Your message: {msg}")
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class CelerySleepTestView(GenericAPIView):
    class CelerySleepInputSerializer(serializers.Serializer):
        duration = serializers.IntegerField(label=_("Duration in s"), min_value=1)
        msg = serializers.CharField(label=_("Test messages"), required=False)

    permission_classes = (IsSuperUser,)
    serializer_class = CelerySleepInputSerializer

    @swagger_auto_schema(responses={200: "Sleep task successfully queued."})
    def post(self, request=None):
        serializer = self.serializer_class(data=request.data)
        if serializer.is_valid():
            duration = serializer.validated_data["duration"]
            msg = serializer.validated_data.get("msg", None)
            sleep_task.delay(duration, msg)
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class SystemInfoAPIView(APIView):
    permission_classes = [IsSuperUser]

    def get(self, request):
        # System Information
        system_info = {
            "system": platform.system(),
            "node": platform.node(),
            "release": platform.release(),
            "version": platform.version(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "hostname": socket.gethostname(),
            "ip_address": socket.gethostbyname(socket.gethostname()),
        }

        # CPU Information
        cpu_times = psutil.cpu_times_percent(interval=1, percpu=False)
        cpu_info = {
            "physical_cores": psutil.cpu_count(logical=False),
            "total_cores": psutil.cpu_count(logical=True),
            "user": cpu_times.user,
            "system": cpu_times.system,
            "idle": cpu_times.idle,
            "nice": getattr(cpu_times, "nice", 0),
            "iowait": getattr(cpu_times, "iowait", 0),
            "irq": getattr(cpu_times, "irq", 0),
            "softirq": getattr(cpu_times, "softirq", 0),
            "steal": getattr(cpu_times, "steal", 0),
            "guest": getattr(cpu_times, "guest", 0),
            "guest_nice": getattr(cpu_times, "guest_nice", 0),
        }

        # Memory Information
        virtual_mem = psutil.virtual_memory()
        memory_info = {
            "total": virtual_mem.total,
            "available": virtual_mem.available,
            "percent": virtual_mem.percent,
            "used": virtual_mem.used,
            "free": virtual_mem.free,
            "active": getattr(virtual_mem, "active", 0),
            "inactive": getattr(virtual_mem, "inactive", 0),
            "buffers": getattr(virtual_mem, "buffers", 0),
            "cached": getattr(virtual_mem, "cached", 0),
            "shared": getattr(virtual_mem, "shared", 0),
            "slab": getattr(virtual_mem, "slab", 0),
        }

        # Disk Information
        disks = []
        for partition in psutil.disk_partitions():
            try:
                usage = psutil.disk_usage(partition.mountpoint)
                disks.append(
                    {
                        "device": partition.device,
                        "mountpoint": partition.mountpoint,
                        "fstype": partition.fstype,
                        "opts": partition.opts,
                        "total": usage.total,
                        "used": usage.used,
                        "free": usage.free,
                        "percent": usage.percent,
                    }
                )
            except PermissionError:
                # Skip partitions that cannot be accessed
                continue

        # Network Information
        net_io = psutil.net_io_counters()
        network_info = {
            "bytes_sent": net_io.bytes_sent,
            "bytes_recv": net_io.bytes_recv,
            "packets_sent": net_io.packets_sent,
            "packets_recv": net_io.packets_recv,
            "errin": net_io.errin,
            "errout": net_io.errout,
            "dropin": net_io.dropin,
            "dropout": net_io.dropout,
        }

        # Assemble all data
        data = {
            "system_info": system_info,
            "cpu_info": cpu_info,
            "memory_info": memory_info,
            "disk_info": disks,
            "network_info": network_info,
        }

        return Response(data)


class SilkRequestDetailAPIView(generics.RetrieveAPIView):
    queryset = Request.objects.all()
    serializer_class = SilkRequestSerializer
    lookup_field = "id"
    permission_classes = [IsSuperUser]
