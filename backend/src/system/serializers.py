# -*- coding: utf-8 -*-
""" """
from rest_framework import serializers
from silk.models import Request

from measuring.models import MeasuringInstrument
from system.models import ArgosRelease, Patch, Update


class ArgosReleaseSerializer(serializers.ModelSerializer):
    """`system.ArgosRelease` Model serializer"""

    class Meta:
        model = ArgosRelease
        fields = (
            "id",
            "version",
            "dependencies",
        )


class PatchSerializer(serializers.ModelSerializer):
    """Serializer for Patch model"""

    url = serializers.HyperlinkedIdentityField("system:patch-detail")
    num_instruments_allocated = serializers.IntegerField(read_only=True)
    num_instruments_applied = serializers.IntegerField(read_only=True)
    file = serializers.FileField(required=False)

    class Meta:
        model = Patch
        fields = (
            "url",
            "id",
            "level",
            "instrument_type",
            "uuid",
            "version_expr",
            "description",
            "created_at",
            "updated_at",
            "file",
            "num_instruments_allocated",
            "num_instruments_applied",
        )
        read_only_fields = (
            "uuid",
            "created_at",
            "updated_at",
        )


class UpdateSerializer(serializers.ModelSerializer):
    """Serializer for Update model"""

    file = serializers.FileField(read_only=False, required=False)
    url = serializers.HyperlinkedIdentityField(
        "system:update-detail", lookup_field="version"
    )
    num_instruments_allocated = serializers.IntegerField(read_only=True)

    class Meta:
        model = Update
        fields = (
            "url",
            "id",
            "version",
            "instrument_type",
            "uuid",
            "version_expr",
            "description",
            "created_at",
            "updated_at",
            "file",
            "num_instruments_allocated",
        )
        read_only_fields = (
            "version",
            "uuid",
            "created_at",
            "updated_at",
        )


class AllocateUpdateToMeasuringInstrumentsRequestSerializer(serializers.Serializer):
    measuring_instrument_ids = serializers.SlugRelatedField(
        many=True, slug_field="serial", queryset=MeasuringInstrument.objects.all()
    )


class SilkRequestSerializer(serializers.ModelSerializer):

    class Meta:
        model = Request
        fields = "__all__"
