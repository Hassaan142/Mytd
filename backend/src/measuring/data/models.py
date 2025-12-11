# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import datetime
from copy import deepcopy

from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.utils.translation import gettext_lazy as _

from measuring.data.managers import (
    AggArgosMeasurementManager,
    ArgosAnalysisTrackObjectManager,
    ArgosMeasurementObjectManager,
)
from measuring.model_fields import (
    ArgosAnalysisTrackField,
    MeasuringObjectDirectionsField,
    MeasuringObjectQualifierField,
    MeasuringObjectVehicleClassField,
)
from measuring.utils.datastructures import (
    MeasuringObjectMultiDirection,
    MeasuringObjectVehicleClass,
)


def _get_measuring_object_multi_direction_field(verbose_name=None):
    return MeasuringObjectDirectionsField(
        verbose_name,
        choices=[
            (
                MeasuringObjectMultiDirection.N,
                _("North"),
            ),
            (
                MeasuringObjectMultiDirection.S,
                _("South"),
            ),
            (
                MeasuringObjectMultiDirection.W,
                _("West"),
            ),
            (
                MeasuringObjectMultiDirection.E,
                _("East"),
            ),
            (
                MeasuringObjectMultiDirection.NW,
                _("North west"),
            ),
            (
                MeasuringObjectMultiDirection.SW,
                _("South west"),
            ),
            (
                MeasuringObjectMultiDirection.NE,
                _("North east"),
            ),
            (
                MeasuringObjectMultiDirection.NW,
                _("North west"),
            ),
        ],
    )


def _get_measuring_object_origin_field():
    return models.PositiveSmallIntegerField(_("Origin"))


def _get_measuring_object_destination_field():
    return models.PositiveSmallIntegerField(_("Destination"))


def _get_measuring_object_vehicle_class_field(null=False):
    return MeasuringObjectVehicleClassField(
        _("Vehicle Class"),
        null=null,
        choices=[
            (
                MeasuringObjectVehicleClass.CAR,
                _("Car"),
            ),
            (
                MeasuringObjectVehicleClass.BICYCLE,
                _("Bicycle"),
            ),
            (
                MeasuringObjectVehicleClass.MOTORBIKE,
                _("Motorbike"),
            ),
            (
                MeasuringObjectVehicleClass.CAR_W_TRAILER,
                _("Car with trailer"),
            ),
            (
                MeasuringObjectVehicleClass.TRANSPORTER_W_WINDOW,
                _("Transporter with window"),
            ),
            (
                MeasuringObjectVehicleClass.TRANSPORTER_WO_WINDOW,
                _("Transporter without window"),
            ),
            (
                MeasuringObjectVehicleClass.TRUCK,
                _("Truck"),
            ),
            (
                MeasuringObjectVehicleClass.TRUCK_W_TRAILER,
                _("Truck with trailer"),
            ),
            (
                MeasuringObjectVehicleClass.SEMI_TRAILER_TRUCK,
                _("Semi trailer truck"),
            ),
            (
                MeasuringObjectVehicleClass.BUS,
                _("Bus"),
            ),
            (
                MeasuringObjectVehicleClass.PEDESTRIAN,
                _("Pedestrian"),
            ),
            (
                MeasuringObjectVehicleClass.PASSENGER_CAR,
                _("Passenger Car"),
            ),
            (
                MeasuringObjectVehicleClass.LIGHT_TRUCK,
                _("Light Truck"),
            ),
            (
                MeasuringObjectVehicleClass.SINGLE_UNIT_TRUCK,
                _("Single-unit Truck"),
            ),
            (
                MeasuringObjectVehicleClass.COMBINATION_UNIT_TRUCK,
                _("Combination Unit Truck"),
            ),
        ],
    )


def _get_measuring_object_speed_field(null=False, blank=False):
    return models.PositiveSmallIntegerField(_("Speed"), null=null, blank=blank)


def _get_measuring_object_timestamp_field():
    return models.DateTimeField(_("Timestamp"))


def _get_measuring_object_related_measurement_field():
    return models.ForeignKey(
        "measuring.Measurement",
        db_index=False,
        # We might want to change this to `CASCADE` in the future.
        on_delete=models.PROTECT,
    )


class ArgosMeasurementObject(models.Model):
    """
    Class that represents an object measured by an ARGOS `measuring.MeasuringInstrument`
    on a crossing or roundabout.
    """

    # Possible improvement: Remove this id and create a composite primary key
    # using object_id and data_set_id
    data_set = models.ForeignKey(
        "measuring.ArgosMeasurementDataSet",
        db_index=False,
        on_delete=models.CASCADE,
        null=True,
        related_name="measurement_objects",
    )
    timestamp = _get_measuring_object_timestamp_field()
    vehicle_class = _get_measuring_object_vehicle_class_field()
    origin_id = _get_measuring_object_origin_field()
    destination_id = _get_measuring_object_destination_field()
    speed = _get_measuring_object_speed_field(null=True, blank=True)
    qualifier = MeasuringObjectQualifierField(_("Qualifier"))
    object_id = models.PositiveIntegerField(verbose_name=_("Object ID"))
    pedestrian_stations_ids = ArrayField(
        base_field=models.PositiveSmallIntegerField(),
        verbose_name=_("Path taken by pedestrian"),
        null=True,
        blank=True,
        default=None,
    )

    objects = ArgosMeasurementObjectManager()

    # Introduced by the object manager
    origin: MeasuringObjectMultiDirection
    destination: MeasuringObjectMultiDirection
    pedestrian_stations: list[MeasuringObjectMultiDirection]

    class Meta:
        # This tells Django's ORM not to manage the table creation,
        # modification, or deletion. We set this to False to enable
        # the use of a composite primary key which includes the timestamp
        # field. This is necessary for compatibility with TimescaleDB, which
        # requires the time field to be part of every index on the model.
        managed = False
        verbose_name = _("ARGOS Measurement Object")
        verbose_name_plural = _("ARGOS Measurement Objects")
        default_related_name = "argos_measurement_objects"
        # unique_together = (("data_set", "timestamp" "object_id"),)
        # index_together = (
        #     (
        #         "data_set",
        #         "timestamp",
        #         "qualifier",
        #     ),
        # )
        ordering = ["data_set", "-timestamp"]
        get_latest_by = "timestamp"

    def __str__(self):
        return "{} ({}-{})".format(
            self.timestamp,
            getattr(self, "origin", self.origin_id),
            getattr(self, "destination", self.destination_id),
        )

    def duplicate(self, *args, **kwargs):
        new_object = deepcopy(self)
        new_object.id = None
        if "data_set" in kwargs:
            new_object.data_set = kwargs["data_set"]

        return new_object


class ArgosAnalysisTrackObject(models.Model):
    data_set = models.ForeignKey(
        "measuring.ArgosMeasurementDataSet",
        on_delete=models.CASCADE,
        related_name="analysis_tracks",
        db_index=True,
    )
    track_id = models.PositiveBigIntegerField(_("Internally generated track id"))
    event_sequence = models.PositiveBigIntegerField(
        _("Internally generated event id of track")
    )
    start_timestamp = models.DateTimeField(_("Track started at"))
    end_timestamp = models.DateTimeField(_("Track ended at"))
    vehicle_class = _get_measuring_object_vehicle_class_field(null=True)
    track_data = ArgosAnalysisTrackField()

    objects = ArgosAnalysisTrackObjectManager()

    class Meta:
        verbose_name = _("ARGOS Analysis Track Object")
        verbose_name_plural = _("ARGOS Analysis Track Objects")
        ordering = ["data_set", "event_sequence", "track_id"]
        managed = False

    def save(self, *args, **kwargs):
        # As redundant error handling
        if self.start_timestamp and self.start_timestamp.year < 2000:
            self.start_timestamp = self.data_set.data_start + datetime.timedelta(
                seconds=self.start_timestamp.timestamp()
            )
        if self.end_timestamp and self.end_timestamp.year < 2000:
            self.end_timestamp = self.data_set.data_start + datetime.timedelta(
                seconds=self.end_timestamp.timestamp()
            )
        super().save(*args, **kwargs)

    def duplicate(self, *args, **kwargs):
        new_track = deepcopy(self)
        new_track.id = None
        if "data_set" in kwargs:
            new_track.data_set = kwargs["data_set"]

        return new_track


class BaseAggData(models.Model):
    class Meta:
        abstract = True

    data_set = models.ForeignKey(
        "measuring.ArgosMeasurementDataSet",
        db_column="data_set_id",
        on_delete=models.DO_NOTHING,
        null=True,
    )
    sampled_time = _get_measuring_object_timestamp_field()
    vehicle_class = _get_measuring_object_vehicle_class_field()
    origin_id = _get_measuring_object_origin_field()
    destination_id = _get_measuring_object_destination_field()
    aggregated_amount = models.IntegerField()
    pedestrian_stations_ids = ArrayField(
        base_field=models.PositiveSmallIntegerField(),
        verbose_name=_("Path taken by pedestrian"),
        null=True,
        blank=True,
        default=None,
    )
    speed_weight = models.FloatField()
    speed = models.FloatField()
    vmin = models.FloatField()
    vmax = models.FloatField()
    v95 = models.FloatField()
    v85 = models.FloatField()
    v50 = models.FloatField()
    v15 = models.FloatField()
    v5 = models.FloatField()

    def duplicate(self, *args, **kwargs):
        new_track = deepcopy(self)
        new_track.id = None
        if "data_set" in kwargs:
            new_track.data_set = kwargs["data_set"]

        return new_track


class AggDataForTerminatedUploads(BaseAggData):
    objects = AggArgosMeasurementManager()

    data_set = models.ForeignKey(
        "measuring.ArgosMeasurementDataSet",
        db_column="data_set_id",
        on_delete=models.DO_NOTHING,
        null=True,
        related_name="terminated_uploaded_measurement_objs",
    )

    class Meta:
        managed = False
        db_table = "agg_data_for_terminated_uploads"


class AggDataForEndlessMeasurements(BaseAggData):
    objects = AggArgosMeasurementManager()

    data_set = models.ForeignKey(
        "measuring.ArgosMeasurementDataSet",
        db_column="data_set_id",
        on_delete=models.DO_NOTHING,
        null=True,
        related_name="endless_measurement_objs",
    )

    class Meta:
        managed = False
        db_table = "argos_data_for_endless_measurement"
