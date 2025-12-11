# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import itertools
import typing
from collections import defaultdict
from urllib.parse import urlparse

import requests
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.fields import CurrentUserDefault
from rest_framework.reverse import reverse
from rest_framework.serializers import as_serializer_error
from rest_framework_nested.relations import NestedHyperlinkedIdentityField
from rest_framework_nested.serializers import NestedHyperlinkedModelSerializer

from accounts.serializers import CurrentOwnerDefault, UserHyperlinkedRelatedField
from measuring.configuration.provision import ArgosProvisionResult
from measuring.data.serializers import MeasuringObjectVehicleClassField
from measuring.models import (
    AirGreenMeasurement,
    AirGreenMeasurementDataSet,
    ArgosInstrumentConfiguration,
    ArgosInstrumentStatus,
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
from measuring.serializer_fields import (
    ArgosDistanceField,
    ArgosDrawnLineField,
    ArgosFileEnvelopeField,
    ArgosMeasurementConfigurationParsedField,
    ArgosMeasurementTimelineField,
    ArgosPolygonField,
    ArgosPortLineField,
    DirectionDictField,
    DirectionField,
    MeasurementHyperlinkedIdentityField,
    MeasuringInstrumentTeltonikaRMSInfoField,
)
from measuring.tasks import UpdateMeasurementDataSetUserTaskStatusCache
from measuring.utils.argos.datastructures import (
    ArgosODFilter,
    od_filter_array_to_tuples,
)
from measuring.utils.argos.port_lines import ArgosPortLines
from measuring.utils.datastructures import (
    ArgosMeasurementTimeline,
    InstrumentTeltonikaRMSInfo,
    MeasuringObjectMultiDirection,
    MeasuringObjectVehicleClass,
)
from measuring.utils.serializer import QueryParameterSerializerWithStartEndMixin
from organizations.serializers import (
    OrganizationHyperlinkedRelatedField,
    OrganizationSerializer,
)
from system.models import MeasuringInstrumentPatch, MeasuringInstrumentUpdate
from system.serializers import PatchSerializer, UpdateSerializer
from utils.django.validators import (
    CsrValidator,
    RSAPublicKeyValidator,
    UniqueValuesValidator,
)
from utils.drf.fields import FrequencyField
from utils.drf.serializers import (
    CoordinatesField,
    SerializerContextRequestAuthStatusMixin,
    serializer_class_factory,
)
from utils.geo import COUNTRY_CHOICES


class NestedMeasuringSiteAddressSerializer(serializers.Serializer):
    """Serialize address parameters"""

    street = serializers.CharField(
        source="address_street", allow_blank=True, required=False
    )
    postal_code = serializers.CharField(
        source="address_postal_code", allow_blank=True, required=False
    )
    city = serializers.CharField(
        source="address_city", allow_blank=True, required=False
    )
    region = serializers.CharField(
        source="address_region", allow_blank=True, required=False
    )
    country_code = serializers.ChoiceField(
        source="address_country_code",
        allow_blank=True,
        required=False,
        choices=COUNTRY_CHOICES,
    )


class MeasuringSiteSerializer(serializers.ModelSerializer):
    """`measuring.MeasuringSite` Model serializer"""

    url = serializers.HyperlinkedIdentityField("measuring:measuring-site-detail")
    creator = UserHyperlinkedRelatedField(default=CurrentUserDefault(), read_only=True)
    owner = OrganizationHyperlinkedRelatedField(
        default=CurrentOwnerDefault(), read_only=True, required=False
    )
    coordinates = CoordinatesField()
    address = NestedMeasuringSiteAddressSerializer(
        source="*", required=False, read_only=False
    )
    instrument_types = serializers.ListField(read_only=True)

    class Meta:
        model = MeasuringSite
        fields = (
            "id",
            "url",
            "name",
            "address",
            "coordinates",
            "creator",
            "owner",
            "instrument_types",
        )


class CopyMeasuringSiteSerializer(serializers.ModelSerializer):
    """`measuring.MeasuringSite` Model serializer"""

    creator = UserHyperlinkedRelatedField(default=CurrentUserDefault(), read_only=True)
    owner = OrganizationHyperlinkedRelatedField(read_only=False)

    class Meta:
        model = MeasuringSite
        fields = (
            "id",
            "creator",
            "owner",
        )

    def validate(self, attrs):
        owner = attrs["owner"]
        if owner is None:
            raise serializers.ValidationError(_("Organization must not be empty"))

        original_instance = MeasuringSite.objects.get(pk=self.instance.id)
        if MeasuringSite.objects.filter(
            owner=owner, coordinates=original_instance.coordinates
        ).exists():
            raise serializers.ValidationError(
                _("Owner already has this measuring site.")
            )

        if owner == original_instance.owner:
            raise serializers.ValidationError(
                _("Owner must not be the same as the owner in original measuring site.")
            )

        return attrs


class CopyMeasurementSerializer(serializers.ModelSerializer):
    """`measuring.MeasuringSite` Model serializer"""

    creator = UserHyperlinkedRelatedField(default=CurrentUserDefault(), read_only=True)
    owner = OrganizationHyperlinkedRelatedField(read_only=False)

    class Meta:
        model = MeasuringSite
        fields = (
            "id",
            "creator",
            "owner",
        )

    def validate(self, attrs):
        owner = attrs["owner"]
        if owner is None:
            raise serializers.ValidationError(_("Organization must not be empty"))

        original_instance = Measurement.objects.get(pk=self.instance.id)
        if owner == original_instance.owner:
            raise serializers.ValidationError(
                _("Owner must not be the same as the owner in original measuring site.")
            )

        return attrs


class NestedMeasurementSnapshotSerializer(serializers.Serializer):
    """
    Serialize image fields
    """

    url = serializers.ImageField(source="snapshot")
    width = serializers.IntegerField(source="snapshot_width")
    height = serializers.IntegerField(source="snapshot_height")


class NestedMeasurementTimeFrameSerializer(serializers.Serializer):
    """ """

    start = serializers.TimeField()
    end = serializers.TimeField()

    def validate(self, attrs):
        if attrs["start"] >= attrs["end"]:
            raise serializers.ValidationError(_("Start must be less than end."))
        return attrs


class NestedMeasurementTrackSerializer(serializers.Serializer):
    """ """

    origin = serializers.ChoiceField(
        choices=[str(c) for c in MeasuringObjectMultiDirection]
    )
    dest = serializers.ChoiceField(
        choices=[str(c) for c in MeasuringObjectMultiDirection]
    )
    weight = serializers.IntegerField(min_value=0, max_value=100)


class MeasurementDataSetSerializer(serializers.ModelSerializer):
    """measuring.MeasurementDataSet Model serializer"""

    measuring_instrument = serializers.HyperlinkedRelatedField(
        "measuring:measuring-instrument-detail",
        lookup_field="serial",
        read_only=True,
    )
    measuring_instrument_serial = serializers.CharField(
        source="measuring_instrument.serial", read_only=True
    )
    data_is_stale = serializers.BooleanField(read_only=True)

    class Meta:
        model = MeasurementDataSet
        fields = (
            "id",
            "measuring_instrument",
            "measuring_instrument_serial",
            "data_start",
            "data_end",
            "data_is_speed_measured",
            "data_count",
            "data_is_stale",
            "uuid",
        )
        read_only_fields = (
            "data_start",
            "data_end",
            "data_is_speed_measured",
            "data_count",
            "data_is_stale",
            "uuid",
        )


class MeasurementSerializer(serializers.ModelSerializer):
    """`measuring.Measurement` Model serializer"""

    url = MeasurementHyperlinkedIdentityField()
    creator = UserHyperlinkedRelatedField(default=CurrentUserDefault(), read_only=True)
    owner = OrganizationHyperlinkedRelatedField(
        default=CurrentOwnerDefault(), read_only=True, required=False
    )
    coordinates = CoordinatesField()
    snapshot = NestedMeasurementSnapshotSerializer(source="*", read_only=True)
    measuring_site = serializers.HyperlinkedRelatedField(
        "measuring:measuring-site-detail",
        queryset=MeasuringSite.objects.none(),
        required=False,
    )
    measuring_site_id = serializers.PrimaryKeyRelatedField(
        source="measuring_site",
        queryset=MeasuringSite.objects.none(),
        required=False,
    )
    direction_names = DirectionDictField(
        child=serializers.CharField(allow_blank=True, allow_null=True),
        required=False,
    )
    name = serializers.CharField(source="measuring_site.name", read_only=True)
    data_start = serializers.DateTimeField(read_only=True)
    data_end = serializers.DateTimeField(read_only=True)
    data_count = serializers.IntegerField(read_only=True)
    data_is_speed_measured = serializers.BooleanField(read_only=True)
    data_is_stale = serializers.BooleanField(read_only=True)
    data_sets = MeasurementDataSetSerializer(many=True)
    remark = serializers.CharField(required=False)

    class Meta:
        model = Measurement
        fields = (
            "id",
            "url",
            "instrument_type",
            "name",
            "data_start",
            "data_end",
            "coordinates",
            "direction_names",
            "snapshot",
            "measuring_site",
            "measuring_site_id",
            "creator",
            "owner",
            "is_accepted",
            "data_is_speed_measured",
            "data_count",
            "data_sets",
            "is_merge",
            "is_merge_valid",
            "data_is_stale",
            "remark",
        )
        read_only_fields = (
            "instrument_type",
            "is_accepted",
            "is_merge",
            "is_merge_valid",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Id needs to be available on `.update()` to assign the nested validate data
        # to the correct data set instance.
        self.fields["data_sets"].child.fields["id"].read_only = False

    def update_data_set(self, instance, validated_data, source_field):
        data_set_serializer: (
            ArgosMeasurementDataSetSerializer | AirGreenMeasurementDataSetSerializer
        ) = source_field.child
        instance.measurement = self.instance
        data_set_serializer.instance = instance
        data_set_serializer.validate(validated_data)
        return data_set_serializer.update(instance, validated_data)

    def update(self, instance, validated_data):
        data_sets_field = self.fields["data_sets"]
        data_sets_data = validated_data.pop(data_sets_field.source, [])
        instance = super().update(instance, validated_data)
        if not data_sets_data:
            return instance
        instance_data_sets_by_id = {
            ds.id: ds for ds in getattr(instance, data_sets_field.source).all()
        }
        for data_set_data in data_sets_data:
            data_set_id = data_set_data.pop("id", None)
            try:
                if not data_set_id:
                    raise serializers.ValidationError(
                        _(
                            "Can not change nested data set. `id` is missing from"
                            " fields."
                        ),
                        code="nested_id_missing",
                    )
                self.update_data_set(
                    instance=instance_data_sets_by_id[data_set_id],
                    validated_data=data_set_data,
                    source_field=data_sets_field,
                )
            except serializers.ValidationError as exc:
                raise serializers.ValidationError(
                    detail={"data_sets": [as_serializer_error(exc)]}
                )
        return instance


class ArgosMeasurementUploadSerializer(serializers.HyperlinkedModelSerializer):
    creator = UserHyperlinkedRelatedField(default=CurrentUserDefault(), read_only=True)
    measuring_instrument = serializers.HyperlinkedRelatedField(
        "measuring:measuring-instrument-detail",
        queryset=MeasuringInstrument.objects.none(),
        lookup_field="serial",
    )
    # measurement = serializers.HyperlinkedRelatedField(
    #     'measuring:measuring-measurement-detail',
    #     queryset=Measurement.objects.none(),
    #     source='data_set.measurement'
    # )
    measurement_id = serializers.PrimaryKeyRelatedField(
        source="data_set.measurement", read_only=True
    )
    configuration_parsed = ArgosMeasurementConfigurationParsedField(read_only=True)
    modified_tracking_results_file = serializers.SerializerMethodField()
    modified_configuration_file = serializers.SerializerMethodField()
    modified_argos_file = serializers.SerializerMethodField()

    class Meta:
        model = ArgosMeasurementUpload

        fields = (
            "id",
            "creator",
            "uploaded_at",
            "measuring_instrument",
            "measurement_time",
            "measurement_id",
            "zip_password",
            "tracking_results_file",
            "modified_tracking_results_file",
            "configuration_file",
            "modified_configuration_file",
            "ui_version",
            "detector_version",
            "tracking_version",
            "counting_version",
            "counting_version_on_upload",
            "configuration_parsed",
            "counting_results_file",
            "argos_file",
            "modified_argos_file",
        )
        read_only_fields = (
            "creator",
            "uploaded_at",
            "measuring_instrument",
            "measurement_time",
            "measurement_id",
            "zip_password",
            "tracking_results_file",
            "modified_tracking_results_file",
            "configuration_file",
            "modified_configuration_file",
            "ui_version",
            "detector_version",
            "tracking_version",
            "counting_version",
            "counting_version_on_upload",
            "configuration_parsed",
            "counting_results_file",
            "argos_file",
            "modified_argos_file",
        )

    def get_modified_tracking_results_file(self, obj):
        return self.context["request"].build_absolute_uri(
            reverse(
                "v1:measuring:argos-measurement-data-sets-generate-modified-tracking-results-file",
                kwargs={
                    "pk": obj.data_set.pk,
                    "measurement_pk": obj.data_set.measurement.pk,
                },
            )
        )

    def get_modified_configuration_file(self, obj):
        return self.context["request"].build_absolute_uri(
            reverse(
                "v1:measuring:argos-measurement-data-sets-generate-modified-config-file",
                kwargs={
                    "pk": obj.data_set.pk,
                    "measurement_pk": obj.data_set.measurement.pk,
                },
            )
        )

    def get_modified_argos_file(self, obj):
        return self.context["request"].build_absolute_uri(
            reverse(
                "v1:measuring:argos-measurement-data-sets-generate-modified-argos-file",
                kwargs={
                    "pk": obj.data_set.pk,
                    "measurement_pk": obj.data_set.measurement.pk,
                },
            )
        )


class BaseMeasurementFileUploadSerializer(serializers.Serializer):
    import_tracks = serializers.BooleanField(default=True)


class MeasurementFileUploadSerializer(BaseMeasurementFileUploadSerializer):
    argos_tusd_file = serializers.CharField()


class MeasurementMergeFilesUploadSerializer(BaseMeasurementFileUploadSerializer):
    argos_tusd_file = serializers.CharField()
    merge_with_argos_tusd_file = serializers.CharField()


class MeasurementFilesUploadSerializer(BaseMeasurementFileUploadSerializer):
    argos_tusd_files = serializers.ListField(
        child=serializers.CharField(), max_length=5
    )


class MeasurementSplitFilesUploadSerializer(BaseMeasurementFileUploadSerializer):
    argos_tusd_file = serializers.CharField()
    merge_with_argos_tusd_file = serializers.CharField(
        required=False, allow_null=True, allow_blank=True
    )
    timelines = serializers.ListField(
        child=ArgosMeasurementTimelineField(), min_length=1
    )

    def validate_timelines(self, value: typing.List[ArgosMeasurementTimeline]):
        timelines = []
        for timeline in value:
            # Maybe validate overlaps here as well?
            if timeline.start > timeline.end:
                raise serializers.ValidationError(
                    {
                        "timelines": _("Invalid timelines provided."),
                    },
                    code="timelines_invalid",
                )
            timelines.append(timeline.dict)
        return timelines

    def validate(self, attrs):
        return super().validate(attrs)


class MeasurementFileUploadedSuccessSerializer(serializers.Serializer):
    measurement_id = serializers.IntegerField()


class ArgosMeasurementDataSetSerializer(MeasurementDataSetSerializer):
    """measuring.ArgosMeasurementDataSet Model serializer"""

    upload = ArgosMeasurementUploadSerializer(required=False, read_only=True)

    directions = serializers.ListField(
        child=DirectionField(),
        validators=[UniqueValuesValidator()],
        max_length=len(MeasuringObjectMultiDirection),
    )
    directions_pedestrians_cls = serializers.ListField(
        child=DirectionField(),
        validators=[UniqueValuesValidator()],
        max_length=len(MeasuringObjectMultiDirection),
    )
    port_lines = serializers.ListField(
        child=ArgosPortLineField(),
        # min_length=2,
        max_length=ArgosMeasurementDataSet.MAX_PORT_LINES,
    )
    distances = serializers.ListField(
        child=ArgosDistanceField(),
        # min_length=1,
        max_length=ArgosMeasurementDataSet.MAX_DISTANCES,
        required=False,
    )
    snapshot = NestedMeasurementSnapshotSerializer(source="*", read_only=True)
    instrument_operation_mode = serializers.SerializerMethodField()
    polygon_mode = serializers.SerializerMethodField()
    # TODO: Custom validator that depends on whether this measurement has
    # polygon mode or not
    polygons = serializers.ListField(
        child=ArgosPolygonField(), min_length=0, max_length=8
    )
    country = serializers.SerializerMethodField()

    class Meta:
        model = ArgosMeasurementDataSet
        fields = MeasurementDataSetSerializer.Meta.fields + (
            "directions",
            "directions_pedestrians_cls",
            "directions_valid",
            "port_lines",
            "distances",
            "snapshot",
            "upload",
            "instrument_operation_mode",
            "country",
            "polygon_mode",
            "polygons",
            "is_streamed",
            "is_endless",
            "can_be_recounted",
        )
        read_only_fields = MeasurementDataSetSerializer.Meta.read_only_fields + (
            "directions_valid",
            "instrument_operation_mode",
            "is_streamed",
            "is_endless",
            "can_be_recounted",
        )

    def get_polygon_mode(self, obj):
        try:
            return obj.upload.configuration_parsed.polygon_mode
        except ArgosMeasurementUpload.DoesNotExist:
            return None

    def get_country(self, obj):
        try:
            return obj.upload.configuration_parsed.country
        except ArgosMeasurementUpload.DoesNotExist:
            return None

    @staticmethod
    def _validate_directions_length(
        directions, port_lines, pedestrian_directions, polygons
    ):
        if directions is None or port_lines is None:
            return

        if len(directions) != len(
            [port_line for port_line in port_lines if not port_line.disabled]
        ):
            raise serializers.ValidationError(
                {
                    "directions": _("Please assign a direction to each port line."),
                },
                code="len_port_lines_not_matched",
            )

        if pedestrian_directions is None or polygons is None:
            return

        if len(pedestrian_directions) != len([polygon for polygon in polygons]):
            raise serializers.ValidationError(
                {
                    "directions_pedestrians_cls": _(
                        "Please assign a direction to each pedestrian polygon."
                    ),
                },
                code="len_polygon_not_matched",
            )

    def _validate_port_lines(self, port_line_names, port_lines, polygons):
        if len(port_lines) < 2 and not polygons:
            raise serializers.ValidationError(
                {
                    "port_lines": _("Ensure this field has at least 2 elements."),
                },
                code="min_length",
            )

        duplicates = [
            name for name in port_line_names if port_line_names.count(name) > 1
        ]

        if duplicates:
            raise ValidationError(
                {
                    "port_lines": _("Port line name appears more than once!"),
                },
                code="double_port_line_name",
            )

        polygon_names = [polygon.name for polygon in polygons]
        duplicates_polygons = [
            name for name in polygon_names if polygon_names.count(name) > 1
        ]

        if duplicates_polygons:
            raise ValidationError(
                {
                    "port_lines": _("Polygon name appears more than once!"),
                },
                code="double_polygon_name",
            )

    def validate(self, attrs):
        distances = attrs.get("distances", None)
        port_lines = attrs.get("port_lines", [])
        if self.instance is not None and self.instance.data_is_speed_measured:
            if distances is None:
                self.fail("required")
            port_line_names = [
                str(pl.name)
                for pl in (port_lines or self.instance.port_lines or [])[:2]
            ]

            if {distances[0].from_port_line, distances[0].to_port_line} != set(
                port_line_names
            ):
                raise ValidationError(
                    "Port line names in `distances` do not match names in `port_lines`"
                )
            create_distance_lines_kwargs = dict(
                distance_line=distances[0].line,
                image_shape=(
                    self.instance.snapshot_width,
                    self.instance.snapshot_height,
                ),
                pitch_angle=self.instance.instrument_config_pitch_angle,
            )
            if len(port_lines) > 1:
                create_distance_lines_kwargs["names"] = port_line_names
            attrs["port_lines"] = ArgosPortLines.create_from_distance_line(
                **create_distance_lines_kwargs
            )
        directions = attrs.get("directions", None)
        pedestrian_directions = attrs.get("directions_pedestrians_cls", None)
        port_lines = attrs.get("port_lines", None)
        polygons = attrs.get("polygons", None)
        if port_lines is None and self.instance is not None:
            port_lines = self.instance.port_lines

        if port_lines is not None:
            port_line_names = [
                str(pl.name) for pl in (port_lines or self.instance.port_lines or [])
            ]
            self._validate_port_lines(
                port_line_names, port_lines, attrs.get("polygons", [])
            )
        ArgosMeasurementDataSetSerializer._validate_directions_length(
            directions, port_lines, pedestrian_directions, polygons
        )
        return attrs

    @transaction.atomic
    def update(
        self,
        instance: typing.Union[ArgosMeasurementDataSet, AirGreenMeasurementDataSet],
        validated_data,
    ):
        old_port_lines = instance.port_lines or []
        old_distances = instance.distances or []
        old_directions = instance.directions or []
        old_polygons = instance.polygons or []
        old_directions_pedestrians_cls = instance.directions_pedestrians_cls or []
        if validated_data:
            instance = super().update(instance, validated_data)

        # Check if portlines, distances, or polygons changed
        # TODO: use some 2d distance algorithm to check if port lines positions changed
        port_lines_changed = instance.port_lines and set(
            [
                frozenset(pl.to_dict(exclude="name").items())
                for pl in instance.port_lines
            ]
        ) != set(
            [frozenset(pl.to_dict(exclude="name").items()) for pl in old_port_lines]
        )

        distances_compare_key = lambda distance: (  # noqa: E731
            distance.line,
            distance.distance,
        )
        distances_changed = set(
            map(distances_compare_key, instance.distances or [])
        ) != set(map(distances_compare_key, old_distances))
        # Python does deep equality check between two dicts. Sets make the code
        # complicated since polygon has lists of portlines which are unhashable
        polygons_changed = instance.polygons and [
            polygon.to_dict(exclude=["name"]) for polygon in instance.polygons
        ] != [polygon.to_dict(exclude=["name"]) for polygon in old_polygons]

        # Do not allow changing if measurement is endless live
        critical_change = any([port_lines_changed, distances_changed, polygons_changed])
        if instance.is_endless and critical_change:
            raise ValidationError(
                _("Polygons cannot be changed in a live-streamed measurement."),
                code="cannot_change_live_measurement_polygons",
            )

        if not instance.can_be_recounted and critical_change:
            raise serializers.ValidationError(
                "Cannot make the counting data stale as recounting period for this"
                " measurement has expired. Thus, changes in port lines, polygons, or"
                " distances are not allowed",
                code="measurement_cannot_be_recounted",
            )

        portlines_directions_changed = instance.directions and set(
            instance.directions
        ) != set(old_directions)

        # Update directions when port line changed
        if port_lines_changed and not portlines_directions_changed:
            if (
                instance.directions_on_port_lines_change
                == instance.DIRECTIONS_INVALIDATE
            ):
                instance.invalidate_directions()
            elif (
                instance.directions_on_port_lines_change
                == instance.DIRECTIONS_RECALCULATE
            ):
                instance.update_directions_from_port_lines()

        if "directions" in validated_data:
            instance.directions_valid = True
            instance.save(update_fields=["directions_valid"])

        polygons_directions_changed = instance.directions_pedestrians_cls and set(
            instance.directions_pedestrians_cls
        ) != set(old_directions_pedestrians_cls)
        # Update directions when polygons changed
        if polygons_changed and not polygons_directions_changed:
            # TODO -Hassan: Verify if directions_valid and od filter logics required
            # for polygons
            if (
                instance.directions_on_port_lines_change
                == instance.DIRECTIONS_RECALCULATE
            ):
                instance.update_pedestrian_polygons_directions_from_polygons()

        if instance.measurement.is_merge:
            # Invalidate directions for all data sets if they do not comply with the
            # first data set
            data_sets = list(instance.measurement.argos.argos_data_sets.all())
            if len(data_sets) > 1:
                first_data_set = data_sets.pop(0)
                for data_set in data_sets:
                    if not data_set.directions:
                        continue
                    if set(data_set.directions) != set(first_data_set.directions):
                        data_set.directions_valid = False
                        data_set.save(update_fields=["directions_valid"])

            # Invalidate merge status if port lines changed
            if port_lines_changed:
                instance.measurement.invalidate_merge()

        # Update data from source if necessary
        if port_lines_changed or distances_changed or polygons_changed:
            instance.invalidate_data()

        return instance

    # noinspection PyMethodMayBeStatic
    def get_instrument_operation_mode(
        self, measurement_data_set: ArgosMeasurementDataSet
    ):
        # This means that at this might be inconsistent (operation mode of the
        # instrument may be changed after the measurement is uploaded) and it
        # will show the latest instance
        try:
            return (
                None
                if not measurement_data_set.measuring_instrument
                or not measurement_data_set.measuring_instrument.status
                else measurement_data_set.measuring_instrument.status.operation_mode
            )
        except ObjectDoesNotExist:
            return None


class ArgosMeasurementSerializer(MeasurementSerializer):
    """Serializer for ARGOS measurements"""

    directions = serializers.ListField(child=DirectionField(), read_only=True)
    directions_pedestrians_cls = serializers.ListField(
        child=DirectionField(), read_only=True
    )
    direction_names_pedestrians_cls = DirectionDictField(
        child=serializers.CharField(allow_blank=True, allow_null=True),
        required=False,
    )
    data_sources = serializers.ListField(child=serializers.CharField(), read_only=True)
    data_sets = ArgosMeasurementDataSetSerializer(source="argos_data_sets", many=True)
    od_matrix = DirectionDictField(
        child=DirectionDictField(child=serializers.IntegerField()),
        required=False,
    )
    od_matrix_pedestrian = DirectionDictField(
        child=DirectionDictField(child=serializers.IntegerField()),
        required=False,
    )
    directions_valid = serializers.BooleanField(read_only=True)
    update_data_task_id = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = ArgosMeasurement
        fields = MeasurementSerializer.Meta.fields + (
            "directions",
            "directions_valid",
            "directions_pedestrians_cls",
            "direction_names_pedestrians_cls",
            "data_sources",
            "data_sets",
            "od_matrix",
            "od_matrix_pedestrian",
            "update_data_task_id",
            "can_be_deleted",
            "pedestrians_polygons_neighbor_map",
        )

        read_only_fields = MeasurementSerializer.Meta.read_only_fields

    def get_od_matrix_pedestrian(self, instance):
        od_filters_by_origin_dest = defaultdict(dict)
        for data_set in getattr(instance, "argos_data_sets").all():  # noqa: B009
            if not data_set.directions_pedestrians_cls or not data_set.polygons:
                continue

            directions_indexed_by_polygon = {
                polygon.name: data_set.directions_pedestrians_cls[idx]
                for idx, polygon in enumerate(data_set.polygons)
            }
            for od_filter in data_set.get_od_filters():
                origin = directions_indexed_by_polygon.get(
                    getattr(od_filter.from_polygon, "name", None)
                )
                dest = directions_indexed_by_polygon.get(
                    getattr(od_filter.to_polygon, "name", None)
                )
                if not origin or not dest:
                    continue
                od_filters_by_origin_dest[origin][dest] = data_set.id
        return od_filters_by_origin_dest

    def get_od_matrix(self, instance):
        od_filters_by_origin_dest = defaultdict(dict)
        for data_set in getattr(instance, "argos_data_sets").all():  # noqa: B009
            if not data_set.directions or not data_set.enabled_port_lines:
                continue

            directions_indexed_by_line = {
                pl.line: data_set.directions[idx]
                for idx, pl in enumerate(data_set.enabled_port_lines)
            }
            for od_filter in data_set.get_od_filters():
                origin = directions_indexed_by_line.get(od_filter.from_port_line)
                dest = directions_indexed_by_line.get(od_filter.to_port_line)
                if not origin or not dest:
                    continue
                od_filters_by_origin_dest[origin][dest] = data_set.id
        return od_filters_by_origin_dest

    def update_od_matrix(self, od_matrix, od_matrix_pedestrian, instance):
        if od_matrix is None:
            return od_matrix

        data_sets_by_id = {}
        old_data_set_filters = {}
        for data_set in instance.argos_data_sets.all():
            if not data_set.directions_valid:
                raise serializers.ValidationError(
                    {
                        "od_matrix": [
                            _("Directions not valid. Please update directions.")
                        ]
                    },
                    code="invalid_directions",
                )
            data_sets_by_id[data_set.id] = data_set
            old_data_set_filters[data_set.id] = data_set.od_filters or []
            data_set.od_filters = []

        for origin, destination in itertools.product(instance.directions, repeat=2):
            try:
                data_set_id = od_matrix[origin][destination]
            except KeyError:
                raise serializers.ValidationError(
                    {
                        "od_matrix": [
                            _("Please provide a complete Origin-Destination matrix.")
                        ]
                    },
                    code="incomplete",
                )
            try:
                data_set = data_sets_by_id[data_set_id]
            except KeyError:
                raise serializers.ValidationError(
                    {"od_matrix": [_("Data set id is not valid.")]},
                    code="invalid_data_set_id",
                )
            try:
                from_pl = data_set.get_port_line_from_direction(origin)
                to_pl = data_set.get_port_line_from_direction(destination)
            except ValueError:
                raise serializers.ValidationError(
                    {"od_matrix": [_("Direction does not exist on data set.")]},
                    code="unknown_direction",
                )

            data_set.od_filters.append(
                ArgosODFilter(
                    from_port_line=from_pl.line,
                    to_port_line=to_pl.line,
                )
            )

        for origin, destination in itertools.product(
            instance.directions_pedestrians_cls, repeat=2
        ):
            try:
                data_set_id = od_matrix_pedestrian[origin][destination]
            except KeyError:
                continue

            try:
                data_set = data_sets_by_id[data_set_id]
            except KeyError:
                raise serializers.ValidationError(
                    {"od_matrix": [_("Data set id is not valid.")]},
                    code="invalid_data_set_id",
                )
            try:
                from_polygon = data_set.get_polygon_from_direction(origin)
                to_polygon = data_set.get_polygon_from_direction(destination)
            except ValueError:
                raise serializers.ValidationError(
                    {"od_matrix": [_("Direction does not exist on data set.")]},
                    code="unknown_direction",
                )

            data_set.od_filters.append(
                ArgosODFilter(
                    from_polygon=from_polygon,
                    to_polygon=to_polygon,
                )
            )

        for data_set_id, data_set in data_sets_by_id.items():
            if set(od_filter_array_to_tuples(data_set.od_filters)) != set(
                od_filter_array_to_tuples(old_data_set_filters[data_set_id])
            ):
                data_set.save(update_fields=["od_filters"])
                data_set.invalidate_data()

        instance.is_merge_valid = True
        instance.save(update_fields=["is_merge_valid"])

    def to_representation(self, instance):
        if instance.is_merge:
            instance.od_matrix = self.get_od_matrix(instance)
            instance.od_matrix_pedestrian = self.get_od_matrix_pedestrian(instance)
        return super().to_representation(instance)

    def update(self, instance, validated_data):
        od_matrix = validated_data.pop("od_matrix", None)
        od_matrix_pedestrian = validated_data.pop("od_matrix_pedestrian", None)
        instance = super().update(instance, validated_data)
        self.update_od_matrix(od_matrix, od_matrix_pedestrian, instance)
        return instance

    def get_update_data_task_id(self, obj):
        return UpdateMeasurementDataSetUserTaskStatusCache(obj.id).get()


class CreateArgosMeasurementWithRandomDataSerializer(ArgosMeasurementSerializer):
    """Serializer for creating measurements with figure based random data"""

    data_sets = ArgosMeasurementDataSetSerializer(
        source="argos_data_sets", many=True, read_only=True
    )
    measuring_instrument = serializers.HyperlinkedRelatedField(
        "measuring:measuring-instrument-detail",
        queryset=MeasuringInstrument.objects.all(),
        lookup_field="serial",
        write_only=True,
    )
    data_start = serializers.DateTimeField(read_only=False)
    data_end = serializers.DateTimeField(read_only=False)
    adt = serializers.IntegerField(
        min_value=100, max_value=20000, write_only=True, required=False
    )
    speed_mu = serializers.IntegerField(
        min_value=5, max_value=150, write_only=True, required=False
    )
    speed_sigma = serializers.IntegerField(
        min_value=1, max_value=10, write_only=True, required=False
    )
    vehicle_class_weights = serializers.ListField(
        child=serializers.IntegerField(min_value=1, max_value=100),
        min_length=len(MeasuringObjectVehicleClass.all_without_groups),
        max_length=len(MeasuringObjectVehicleClass.all_without_groups),
        write_only=True,
        required=False,
    )
    daily_hour_weights = serializers.ListField(
        child=serializers.IntegerField(min_value=0, max_value=100),
        min_length=24,
        max_length=24,
        write_only=True,
        required=False,
    )
    directions = serializers.ListField(
        child=DirectionField(),
        validators=[UniqueValuesValidator()],
        min_length=2,
        max_length=len(MeasuringObjectMultiDirection),
        default=["N", "S", "W", "E"],
        required=False,
    )
    track_weights = serializers.ListField(
        child=NestedMeasurementTrackSerializer(),
        min_length=2,
        max_length=len(MeasuringObjectMultiDirection) ** 2,
        write_only=True,
        required=False,
    )
    time_frame = NestedMeasurementTimeFrameSerializer(write_only=True, required=False)

    class Meta:
        model = ArgosMeasurement
        fields = ArgosMeasurementSerializer.Meta.fields + (
            "measuring_instrument",
            "adt",
            "speed_mu",
            "speed_sigma",
            "vehicle_class_weights",
            "daily_hour_weights",
            "directions",
            "track_weights",
            "time_frame",
        )
        read_only_fields = MeasurementSerializer.Meta.read_only_fields

    def validate(self, attrs):
        track_weights = attrs.get("track_weights", None)
        directions = attrs.get("directions", None)

        if track_weights:
            if len(track_weights) != len(
                set(
                    [
                        (
                            track["origin"],
                            track["dest"],
                        )
                        for track in track_weights
                    ]
                )
            ):
                raise serializers.ValidationError(_("Tracks are not unique."))

            if directions:
                if len(track_weights) < len(directions) ** 2:
                    raise serializers.ValidationError(_("Tracks are incomplete."))

        return super().validate(attrs)

    def create(self, validated_data):
        directions = validated_data.pop("directions")
        track_weights = validated_data.pop("track_weights", None)
        time_frame = validated_data.pop("time_frame", None)
        instrument_type = validated_data.pop("instrument_type", None)  # noqa: F841

        # arrange directions
        directions = [MeasuringObjectMultiDirection(v) for v in directions]

        # arrange track weights
        if track_weights is not None:
            ind_track_weights = {
                (
                    MeasuringObjectMultiDirection(t["origin"]),
                    MeasuringObjectMultiDirection(t["dest"]),
                ): t["weight"]
                for t in track_weights
            }
            track_weights = [
                ind_track_weights[v] for v in itertools.product(*[directions] * 2)
            ]

        # arrange time frame
        time_frame = (
            None
            if not time_frame
            else (
                time_frame["start"],
                time_frame["end"],
            )
        )

        kwargs = validated_data
        kwargs["directions"] = directions
        kwargs["track_weights"] = track_weights
        kwargs["time_frame"] = time_frame

        instance = self.Meta.model(
            measuring_site=kwargs.pop("measuring_site", None),
            creator=kwargs.pop("creator", None),
            owner=kwargs.pop("owner", None),
            coordinates=kwargs.pop("coordinates", None),
            direction_names=kwargs.pop("direction_names", None),
        )
        instance.create_data_set_from_random_data(**kwargs)
        return instance


class MeasurementDataGETQuerySerializer(QueryParameterSerializerWithStartEndMixin):
    freq = FrequencyField(
        write_only=True, allow_blank=True, required=False, default="15T"
    )
    vehicle_classes = MeasuringObjectVehicleClassField(
        write_only=True,
        allow_null=True,
        required=False,
        default=MeasuringObjectVehicleClass.all_without_groups,
    )

    def get_vehicle_classes_from_query_params(self, params):
        return params.getlist("vehicle_classes")


class PedestrianIntermediateStationsGETQuerySerializer(
    QueryParameterSerializerWithStartEndMixin
):
    pass


class MeasuringInstrumentSerializer(serializers.ModelSerializer):
    """`measuring.MeasuringInstrument` Model serializer"""

    postpaid_currency = serializers.SerializerMethodField()

    # compatibility with react client which currently does not allow setting
    # the cache key from a custom field and thus requires an `id` field in the
    # response whose value is used as key
    id = serializers.CharField(source="serial", read_only=True)
    url = serializers.HyperlinkedIdentityField(
        "measuring:measuring-instrument-detail", lookup_field="serial"
    )
    owner = OrganizationHyperlinkedRelatedField(
        default=CurrentOwnerDefault(), read_only=True, required=False
    )
    patches = serializers.HyperlinkedIdentityField(
        "measuring:measuring-instruments-patches-list",
        lookup_field="serial",
        lookup_url_kwarg="measuring_instrument_serial",
    )
    is_provision_completed = serializers.BooleanField(read_only=True)
    n_configurations = serializers.IntegerField(read_only=True)
    version = serializers.CharField(read_only=True)
    postpaid_rate_per_hour = serializers.DecimalField(
        max_digits=6,
        decimal_places=2,
        coerce_to_string=False,
        required=False,
        allow_null=True,
    )
    confirm_flat_rate_charge = serializers.BooleanField(required=False, write_only=True)

    class Meta:
        model = MeasuringInstrument
        fields = (
            "id",
            "url",
            "instrument_type",
            "serial",
            "version",
            "owner",
            "n_configurations",
            "is_provision_completed",
            "flat_rate_start_date",
            "flat_rate_end_date",
            "postpaid_enabled",
            "postpaid_rate_per_hour",
            "confirm_flat_rate_charge",
            "postpaid_currency",
            "patches",
        )

    def validate(self, attrs):
        flat_rate_start_date = attrs.get("flat_rate_start_date", None)
        flat_rate_end_date = attrs.get("flat_rate_end_date", None)

        if (
            flat_rate_start_date
            and flat_rate_end_date
            and flat_rate_start_date > flat_rate_end_date
        ):
            raise serializers.ValidationError(
                {
                    "flat_rate_start_date": _(
                        "Start date can not be greater than end date."
                    )
                },
                code="exceeds_end_date",
            )

        # Test that a non-superuser needs to confirm that he is being charged
        # when activating a flat rate
        has_flat_rate_changed = flat_rate_start_date != (
            None if not self.instance else self.instance.flat_rate_start_date
        ) or flat_rate_end_date != (
            None if not self.instance else self.instance.flat_rate_end_date
        )
        request = self.context.get("request")
        if (
            request
            and hasattr(request, "user")
            and not request.user.is_superuser
            and has_flat_rate_changed
            and MeasuringInstrument.test_is_flat_rate_active(
                flat_rate_start_date, flat_rate_end_date
            )
        ):
            if not attrs.get("confirm_flat_rate_charge", False):
                raise serializers.ValidationError(
                    {
                        "confirm_flat_rate_charge": _(
                            "Please confirm that DataCollect TrafficSystems GmbH"
                            " charges for activating the flat rate."
                        )
                    },
                    code="invalid",
                )
            attrs["flat_rate_change_confirmed"] = True

        return attrs

    def get_postpaid_currency(self, obj):
        return obj.owner.billing_currency if obj.owner else None

    def validate_postpaid_rate_per_hour(self, value):
        if not value and self.initial_data.get("postpaid_enabled", False):
            raise serializers.ValidationError(
                _("Set a non-zero value"),
                code="blank",
            )
        return value

    def to_representation_argos(self, instance):
        self.fields["configurations"] = serializers.HyperlinkedIdentityField(
            f"measuring:measuring-instruments-{instance.instrument_type}-configurations-list",
            lookup_field="serial",
            lookup_url_kwarg="measuring_instrument_serial",
        )
        self.fields["status"] = ArgosInstrumentStatusSerializer(
            read_only=True, context=self.context
        )

    def to_representation(self, instance):
        to_representation_device_type_func = getattr(
            self, f"to_representation_{instance.instrument_type}", None
        )
        if to_representation_device_type_func:
            to_representation_device_type_func(instance)
        return super().to_representation(instance)


class MeasuringInstrumentSerializerWithNestedOwner(MeasuringInstrumentSerializer):
    """special `measuring.MeasuringInstrument` Model serializer
    that serialized the owner as nested object on representation"""

    def to_representation(self, instance):
        self.fields["owner"] = OrganizationSerializer(
            default=CurrentOwnerDefault(), many=False, read_only=True
        )
        return super().to_representation(instance)


class ArgosInstrumentProvisionSerializer(serializers.ModelSerializer):
    """serializer class for ARGOS provision action"""

    device_public_key = serializers.CharField(
        source="measuring_instrument.device_public_key",
        validators=[RSAPublicKeyValidator()],
        trim_whitespace=False,
    )
    csr = serializers.CharField(
        required=False,
        validators=[CsrValidator()],
        trim_whitespace=False,
    )
    teltonika_gateway = MeasuringInstrumentTeltonikaRMSInfoField(
        required=False, default={}, allow_null=True
    )
    system_version = serializers.CharField(required=False)

    class Meta:
        model = ArgosInstrumentStatus
        fields = (
            "device_public_key",
            "jetpack_version",
            "jetson_version",
            "system_user_password",
            "operation_mode",
            "csr",
            "teltonika_gateway",
            "system_version",
            "ui_version",
            "detector_version",
            "tracking_version",
            "counting_version",
        )


class ArgosInstrumentProvisionResponseSerializer(serializers.Serializer):
    """read only serializer class for ARGOS provision action response"""

    serial = serializers.CharField(source="measuring_instrument.serial", read_only=True)
    system_version = serializers.CharField(
        source="measuring_instrument.version", read_only=True
    )
    device_public_key = serializers.CharField(
        source="measuring_instrument.device_public_key",
        read_only=True,
        trim_whitespace=False,
    )
    wifi_ssid = serializers.CharField(source="argos_instrument_status.wifi_ssid")
    wifi_password = serializers.CharField(
        source="argos_instrument_status.wifi_password"
    )
    wifi_protocol = serializers.CharField(
        source="argos_instrument_status.wifi_protocol"
    )
    server_public_key = serializers.CharField(
        source="measuring_instrument.server_public_key",
        read_only=True,
        trim_whitespace=False,
    )
    gui_username = serializers.CharField(
        source="argos_instrument_status.default_gui_username"
    )
    gui_password = serializers.CharField(
        source="argos_instrument_status.default_gui_password"
    )
    gui_customer_name = serializers.CharField(
        source="argos_instrument_status.default_gui_customer_name"
    )
    gui_customer_description = serializers.CharField(
        source="argos_instrument_status.default_gui_customer_description"
    )
    created_at = serializers.DateTimeField(source="argos_instrument_status.created_at")
    super_admin_username = serializers.CharField(
        source="argos_instrument_status.default_gui_admin_username"
    )
    super_admin_password = serializers.CharField(
        source="argos_instrument_status.default_gui_admin_password"
    )
    system_user_password = serializers.CharField(
        source="argos_instrument_status.system_user_password"
    )
    ui_version = serializers.CharField(source="argos_instrument_status.ui_version")
    detector_version = serializers.CharField(
        source="argos_instrument_status.detector_version"
    )
    tracking_version = serializers.CharField(
        source="argos_instrument_status.tracking_version"
    )
    counting_version = serializers.CharField(
        source="argos_instrument_status.counting_version"
    )
    operation_mode = serializers.CharField(
        source="argos_instrument_status.operation_mode"
    )
    cert = serializers.CharField(source="http_ssl_cert")
    private_key = serializers.CharField(source="http_ssl_private_key")
    aws_iot_pem = serializers.SerializerMethodField(
        label=_("AWS IoT certificate signing request")
    )
    aws_root_certs = serializers.SerializerMethodField(
        label=_("AWS IoT root certificates")
    )
    aws_mqtt_host = serializers.SerializerMethodField(label=_("AWS IoT MQTT host"))
    aws_mqtt_port = serializers.SerializerMethodField(label=_("AWS IoT MQTT port"))
    aws_mqtt_topic = serializers.SerializerMethodField(label=_("AWS IoT MQTT topic"))

    def get_teltonika_gateway(self, obj: ArgosProvisionResult):
        if not obj.argos_instrument_status.has_teltonika_rms_support:
            return None
        rms_info: InstrumentTeltonikaRMSInfo = (
            obj.argos_instrument_status.teltonika_rms_info
        )
        ret = {
            "attempted_registration": bool(rms_info),
            "attempted_network_config": False,
        }
        if rms_info:
            ret["registration_success"] = bool(rms_info.rms_device_id)
            if bool(rms_info.rms_device_id):
                ret["rms_device_id"] = rms_info.rms_device_id
        return ret

    def get_aws_iot_pem(self, obj: ArgosProvisionResult):
        if obj.aws_iot_cert is None:
            return None
        return obj.aws_iot_cert.pem

    def get_aws_root_certs(self, obj: ArgosProvisionResult):
        if obj.aws_iot_cert is None:
            return None
        return {
            urlparse(root_ca_url)
            .path.rstrip("/")
            .split("/")[-1]: requests.get(root_ca_url)
            .text
            for root_ca_url in settings.AWS_IOT_ROOT_CA_URLS
        }

    def get_aws_mqtt_host(self, obj: ArgosProvisionResult):
        if obj.aws_iot_cert is None:
            return None
        return settings.AWS_IOT_ENDPOINT

    def get_aws_mqtt_port(self, obj: ArgosProvisionResult):
        if obj.aws_iot_cert is None:
            return None
        return settings.AWS_IOT_PORT

    def get_aws_mqtt_topic(self, obj: ArgosProvisionResult):
        if obj.aws_iot_cert is None:
            return None
        return settings.AWS_IOT_ARGOS_DEVICE_TOPIC.format(
            serial=obj.measuring_instrument.serial
        )


class BaseInstrumentConfigurationSerializer(NestedHyperlinkedModelSerializer):
    """Base serializer for all measuring instrument configuration models"""

    url = NestedHyperlinkedIdentityField(
        view_name="measuring:measuring-instruments-argos-configurations-detail",
        parent_lookup_kwargs={
            "measuring_instrument_serial": "measuring_instrument__serial",
        },
    )
    creator = UserHyperlinkedRelatedField(default=CurrentUserDefault(), read_only=True)
    measuring_instrument = serializers.HyperlinkedRelatedField(
        "measuring:measuring-instrument-detail",
        read_only=True,
        lookup_field="serial",
    )
    measuring_instrument_serial = serializers.CharField(
        source="measuring_instrument.serial", read_only=True
    )
    instrument_type = serializers.CharField(
        source="measuring_instrument.instrument_type", read_only=True
    )


class ArgosInstrumentConfigurationSerializer(BaseInstrumentConfigurationSerializer):
    class Meta:
        model = ArgosInstrumentConfiguration
        distributor_or_super_user_only_fields = (
            "record_video",
            "video_quality",
            "battery_type",
            "battery_ta_hours",
            "battery_standby_hours",
            "battery_count",
            "gui_admin_username",
            "gui_admin_password",
        )
        super_user_only_fields = ("debug_mode",)
        fields = (
            (
                "id",
                "url",
                "measuring_instrument",
                "measuring_instrument_serial",
                "instrument_type",
                "gui_username",
                "gui_password",
                "gui_customer_name",
                "gui_customer_description",
                "distance_measurement",
                "file",
                "creator",
                "created_at",
            )
            + distributor_or_super_user_only_fields
            + super_user_only_fields
        )
        read_only_fields = ("file", "creator", "created_at")

    def validate(self, attrs):
        attrs = self._validate_video_quality(attrs)

        return attrs

    @staticmethod
    def _validate_video_quality(attrs):
        record_video = attrs.get("record_video", False)
        video_quality = attrs.get("video_quality", None)
        if record_video is True and video_quality is None:
            raise serializers.ValidationError(
                {
                    "video_quality": _("This field may not be blank."),
                },
                code="blank",
            )

        return attrs


class ArgosInstrumentConfigurationNestedCreatorSerializer(serializers.ModelSerializer):
    """
    Serializer for embedding the creator in `ArgosInstrumentConfigurationSerializer`.
    """

    url = serializers.HyperlinkedIdentityField(view_name="accounts:user-detail")

    class Meta:
        model = get_user_model()
        fields = (
            "url",
            "id",
            "email",
        )


class ArgosInstrumentConfigurationSerializerWithNestedCreator(
    ArgosInstrumentConfigurationSerializer
):
    """
    Special `measuring.ArgosInstrumentConfiguration` Model serializer
    that serializes the owner as nested object.
    """

    creator = ArgosInstrumentConfigurationNestedCreatorSerializer(
        default=CurrentUserDefault(), many=False, read_only=True
    )


class ArgosInstrumentTeltonikaRMSInfoSerializer(
    serializers.ModelSerializer, SerializerContextRequestAuthStatusMixin
):
    teltonika_rms_connect_url = serializers.SerializerMethodField(read_only=True)
    teltonika_rms_password = serializers.SerializerMethodField(
        read_only=True, default=None
    )
    teltonika_rms_connect_expiry = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = ArgosInstrumentStatus
        fields = (
            "teltonika_rms_connect_url",
            "teltonika_rms_password",
            "teltonika_rms_connect_expiry",
        )

    def get_teltonika_rms_connect_url(self, obj: ArgosInstrumentStatus):
        if obj.is_rms_connection_available:
            return "https://{}".format(
                obj.teltonika_rms_info.rms_connect_info.connect_url
            )

    def get_teltonika_rms_password(self, obj: ArgosInstrumentStatus):
        if self.request.user and self.request.user.is_superuser:
            return obj.teltonika_rms_info.password if obj.teltonika_rms_info else None

    def get_teltonika_rms_connect_expiry(self, obj: ArgosInstrumentStatus):
        if obj.is_rms_connection_available:
            return obj.teltonika_rms_info.rms_connect_info.connect_end_time


class ArgosInstrumentStatusSerializer(
    SerializerContextRequestAuthStatusMixin, serializers.ModelSerializer
):
    """read only serializer class for ARGOS status"""

    teltonika = ArgosInstrumentTeltonikaRMSInfoSerializer(
        source="*", read_only=True, many=False
    )
    system_version = serializers.CharField(
        source="measuring_instrument.version", read_only=True
    )

    class Meta:
        model = ArgosInstrumentStatus
        fields = (
            "wifi_ssid",
            "wifi_password",
            "external_wifi_ssid",
            "external_wifi_ip_address",
            "system_version",
            "jetson_version",
            "jetpack_version",
            "default_gui_admin_username",
            "default_gui_admin_password",
            "system_user_password",
            "operation_mode",
            "has_teltonika_rms_support",
            "teltonika",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.request and (
            not self.request.user or not self.request.user.is_superuser
        ):
            self.fields.pop("jetson_version")
            self.fields.pop("jetpack_version")
            self.fields.pop("default_gui_admin_username")
            self.fields.pop("default_gui_admin_password")
            self.fields.pop("system_user_password")


class ArgosMeasurementInferPortlinesRequestSerializer(serializers.Serializer):
    """Request Serializer for infer-portlines API method"""

    distance_line = ArgosDrawnLineField(required=True)


class ArgosMeasurementInferPortLinesResponseSerializer(serializers.Serializer):
    """Response Serializer for infer-portlines API method"""

    port_lines = serializers.ListField(
        child=ArgosPortLineField(),
        min_length=2,
        max_length=ArgosMeasurementDataSet.MAX_PORT_LINES,
    )


class AirGreenMeasurementDataSetSerializer(MeasurementDataSetSerializer):
    """measuring.AirGreenMeasurementDataSet Model serializer"""

    class Meta:
        model = AirGreenMeasurementDataSet
        fields = MeasurementDataSetSerializer.Meta.fields


class AirGreenMeasurementSerializer(MeasurementSerializer):
    data_sets = AirGreenMeasurementDataSetSerializer(
        source="airgreen_data_sets", many=True
    )

    class Meta:
        model = AirGreenMeasurement
        fields = MeasurementSerializer.Meta.fields + ("data_sets",)


class TaskIdSerializer(serializers.Serializer):
    task_id = serializers.UUIDField(label="Task Id")


class MeasuringInstrumentPatchSerializer(BaseInstrumentConfigurationSerializer):
    url = NestedHyperlinkedIdentityField(
        view_name="measuring:measuring-instruments-patches-detail",
        lookup_field="patch_id",
        lookup_url_kwarg="patch_id",
        parent_lookup_kwargs={
            "measuring_instrument_serial": "measuring_instrument__serial",
        },
    )
    patch = serializer_class_factory(
        PatchSerializer,
        name_suffix="Nested",
        fields=["url", "id", "level", "version_expr", "description"],
    )(read_only=True, many=False)
    system_user_passwords = serializers.ListField(
        source="get_system_user_passwords", read_only=True
    )
    configuration_data = serializers.JSONField(
        source="get_configuration_data", read_only=True
    )

    class Meta:
        model = MeasuringInstrumentPatch
        fields = (
            "url",
            "id",
            "patch",
            "file",
            "applied",
            "created_at",
            "updated_at",
            "new_system_user_password",
            "old_system_user_password",
            "system_user_passwords",
            "configuration_data",
        )
        read_only_fields = (
            "file",
            "created_at",
            "updated_at",
            "old_system_user_password",
            "system_user_passwords",
            "configuration_data",
        )


class MeasuringInstrumentUpdateSerializer(BaseInstrumentConfigurationSerializer):
    url = NestedHyperlinkedIdentityField(
        view_name="measuring:measuring-instruments-updates-detail",
        lookup_field="update_id",
        lookup_url_kwarg="update_id",
        parent_lookup_kwargs={
            "measuring_instrument_serial": "measuring_instrument__serial",
        },
    )
    update = serializer_class_factory(
        UpdateSerializer,
        name_suffix="Nested",
        fields=["url", "id", "version", "version_expr", "description"],
    )(read_only=True, many=False)
    configuration_data = serializers.JSONField(
        source="get_configuration_data", read_only=True
    )

    class Meta:
        model = MeasuringInstrumentUpdate
        fields = (
            "url",
            "id",
            "update",
            "file",
            "applied",
            "created_at",
            "updated_at",
            "configuration_data",
        )
        read_only_fields = (
            "file",
            "created_at",
            "updated_at",
            "configuration_data",
        )


class InstrumentIPAddressRequestSerializer(serializers.Serializer):
    """Serializer class for encrypted request data of set wifi ip address action"""

    signature = serializers.CharField(
        required=True, allow_blank=False, allow_null=False
    )
    message = serializers.CharField(required=True, allow_blank=False, allow_null=False)


class InstrumentIPAddressRequestDataSerialier(serializers.Serializer):
    """Serializer class for decrypted request data of set wifi ip address action"""

    network = serializers.CharField(required=True, allow_blank=False, allow_null=False)
    ip = serializers.CharField(required=True, allow_blank=False, allow_null=False)
    detectorVersion = serializers.CharField(
        required=False, allow_blank=True, allow_null=True
    )
    trackingVersion = serializers.CharField(
        required=False, allow_blank=True, allow_null=True
    )
    countingVersion = serializers.CharField(
        required=False, allow_blank=True, allow_null=True
    )
    systemVersion = serializers.CharField(
        required=False, allow_blank=True, allow_null=True
    )


class FailedMeasurementUploadFileSerializer(serializers.ModelSerializer):
    class Meta:
        model = FailedMeasurementFile
        fields = "__all__"


class FailedMeasurementUploadSerializer(serializers.ModelSerializer):
    files = FailedMeasurementUploadFileSerializer(many=True)

    class Meta:
        model = FailedMeasurementUpload
        fields = "__all__"


class VerifyFileEnvelopeRequestSerializer(serializers.Serializer):
    file_ids = serializers.ListField(
        child=serializers.CharField(max_length=255),
        required=True,
        min_length=1,
        max_length=2,
    )


class FileValididtyDataSerializer(serializers.Serializer):
    envelope = ArgosFileEnvelopeField(read_only=True)
    instrument = MeasuringInstrumentSerializer(read_only=True)


class VerifyFileEnvelopeResponseSerializer(serializers.Serializer):
    data = serializers.ListField(child=FileValididtyDataSerializer())
