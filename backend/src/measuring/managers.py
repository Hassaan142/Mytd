# -*- coding: utf-8 -*-

from __future__ import annotations

import io
import os
import sys
import typing
from abc import ABCMeta, abstractmethod

from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.gis import geos
from django.contrib.gis.measure import Distance
from django.core.files import File
from django.core.files.images import ImageFile
from django.db import models
from django.utils import timezone
from track_counting.component.counting_status import CountingStatus
from track_counting.settings import DEFAULT_CAMERA_PITCH_ANGLE

from billing.models import Invoice
from measuring.configuration.exceptions import MeasuringInstrumentArgosMissingProvision
from measuring.data.random import generate_random_data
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
from measuring.importing.argos import (
    ArgosMeasurementFile,
    ArgosMeasurementFileParser,
    ArgosMissingFileException,
    ArgosRdpConfigurationFileParser,
    ArgosXmlConfigurationFileParser,
)
from measuring.utils.datastructures import (
    MeasuringObjectMultiDirection,
    MeasuringObjectVehicleClass,
)

if typing.TYPE_CHECKING:
    from measuring.models import ArgosMeasurement, ArgosMeasurementDataSet

NORTH_ATLANTIC_COORDS = geos.point.Point(35.15303868519649, -44.6484375, srid=4326)


def _infer_owner(creator=None, measuring_site=None):
    if creator:
        return creator.organization
    if measuring_site:
        return measuring_site.owner


def _build_snapshot_from_file(snapshot_f):
    snapshot = None
    if snapshot_f:
        snapshot = ImageFile(snapshot_f, name="snapshot.jpg")
    return snapshot


class MeasuringSiteManager(models.Manager):
    def get_or_create_in_radius(
        self, point, distance_in_m, creator=None, owner=None, defaults=None
    ):
        assert (
            creator is not None or owner is not None
        ), "Either provide the `creator` user or the `owner` organization."

        if defaults is None:
            defaults = {}

        defaults["coordinates"] = point
        defaults["creator"] = creator
        return self.get_or_create(
            coordinates__distance_lt=(point, Distance(m=distance_in_m)),
            owner=owner or creator.organization,
            defaults=defaults,
        )


class MeasurementManagerABC(models.Manager, metaclass=ABCMeta):
    @property
    @abstractmethod
    def _instrument_type(self):
        pass

    @property
    def measuring_site_class(self):
        return self.model._meta.get_field("measuring_site").remote_field.model

    def create(
        self,
        creator=None,
        owner=None,
        measuring_site=None,
        coordinates=None,
        measuring_site_kwargs=None,
        direction_names=None,
        snapshot_f=None,
        use_temporary_coordinates=False,
        **kwargs,
    ):
        if not measuring_site and use_temporary_coordinates:
            coordinates = NORTH_ATLANTIC_COORDS

        if not measuring_site and not creator and kwargs.get("creator_id"):
            creator = get_user_model().objects.get(id=kwargs.get("creator_id"))

        if owner is None:
            owner = _infer_owner(creator=creator, measuring_site=measuring_site)

        assert owner, (
            "Either provide the `creator` user, the `owner` organization or a measuring"
            " site where `owner` is set."
        )

        if measuring_site is None and coordinates is not None:
            # find site in a 50m radius or create a new site
            (
                measuring_site,
                created,
            ) = self.measuring_site_class.objects.get_or_create_in_radius(
                coordinates, 50, creator, owner, defaults=measuring_site_kwargs
            )

        if measuring_site is not None and coordinates is None:
            coordinates = measuring_site.coordinates
        if direction_names is None:
            direction_names = {}

        return super().create(
            measuring_site=measuring_site,
            creator=creator,
            owner=owner,
            instrument_type=self._instrument_type,
            coordinates=coordinates,
            direction_names=direction_names,
            snapshot=_build_snapshot_from_file(snapshot_f),
            **kwargs,
        )


class MeasurementDataSetManagerABC(models.Manager, metaclass=ABCMeta):
    @property
    @abstractmethod
    def measurement_rel_name(self):
        pass

    def create(
        self,
        *,
        measuring_instrument=None,
        validate_unique_measurement_measuring_instrument=False,
        **kwargs,
    ):
        assert (
            self.measurement_rel_name in kwargs
        ), f"{self.measurement_rel_name} is missing from keyword arguments."

        measurement = kwargs[self.measurement_rel_name]

        if validate_unique_measurement_measuring_instrument:
            if self.filter(
                measurement=measurement, measuring_instrument=measuring_instrument
            ).exists():
                raise MeasurementCreateDataSetMeasuringInstrumentAlreadyExistsException(
                    measurement=measurement, measuring_instrument=measuring_instrument
                )

        return super().create(
            measurement=measurement.base_ptr,
            measuring_instrument=measuring_instrument,
            **kwargs,
        )


class ArgosMeasurementManager(MeasurementManagerABC):
    _instrument_type = "argos"


class ArgosMeasurementDataSetManager(MeasurementDataSetManagerABC):
    _instrument_type = "argos"
    measurement_rel_name = "argos_measurement"
    use_in_migrations = True

    def create(
        self,
        *,
        measuring_instrument=None,
        port_lines=None,
        directions=None,
        distances=None,
        od_filters=None,
        snapshot_f=None,
        data_source_type=None,
        data_start=None,
        data_end=None,
        data_count=None,
        data_is_speed_measured=False,
        validate_unique_measurement_measuring_instrument=False,
        **kwargs,
    ):
        if data_source_type is None:
            data_source_type = self.model.DATA_SOURCE_TYPE_SYSTEM
        if data_count is None:
            data_count = 0

        return super().create(
            measuring_instrument=measuring_instrument,
            data_start=data_start,
            data_end=data_end,
            data_count=data_count,
            data_is_speed_measured=data_is_speed_measured,
            directions=directions,
            port_lines=port_lines,
            distances=distances,
            od_filters=od_filters,
            data_source_type=data_source_type,
            snapshot=_build_snapshot_from_file(snapshot_f),
            **kwargs,
        )

    def _get_measuring_instrument(self, *, serial, owner, user, measurement_quota=0):

        measuring_instrument_class = apps.get_model(
            app_label="measuring", model_name="MeasuringInstrument"
        )
        # measuring instrument should exist and should be assigned
        # to the owner

        query_kwargs = {"instrument_type": self._instrument_type, "serial": serial}

        if not user.is_superuser:
            query_kwargs["owner"] = user.organization

        try:
            from measuring.models import MeasuringInstrument

            measuring_instrument: MeasuringInstrument = (
                measuring_instrument_class.objects.get(**query_kwargs)
            )

        except measuring_instrument_class.DoesNotExist:
            raise MeasuringInstrumentActivationMissingError(
                f"Device ({serial}) "
                "does not exist or is not assigned to your organization."
            )

        if measuring_instrument.postpaid_enabled:
            return measuring_instrument
        if (
            owner.max_quota != 0
            and owner.max_quota <= owner.current_quota
            and measuring_instrument.flat_rate_end_date is not None
            and timezone.now() > measuring_instrument.flat_rate_end_date
        ):
            raise MeasuringInstrumentFlatRateExpiredQuotaExceededError(
                f"Flat rate expired and quota exceeded for device ({serial})."
            )

        if (
            owner.max_quota != 0
            and owner.max_quota <= owner.current_quota
            and measuring_instrument.flat_rate_start_date is not None
            and timezone.now() < measuring_instrument.flat_rate_start_date
        ):
            raise MeasuringInstrumentFlatRateNotStartedYetQuotaExceededError(
                f"Flat rate not started yet and quota exceeded for device ({serial})."
            )

        if (
            measuring_instrument.flat_rate_end_date is not None
            and timezone.now() > measuring_instrument.flat_rate_end_date
            and owner.max_quota <= owner.current_quota
        ):
            raise MeasuringInstrumentFlatRateExpiredError(
                f"Flat Rate for device ({serial}) expired."
            )

        if (
            measuring_instrument.flat_rate_start_date is not None
            and timezone.now() < measuring_instrument.flat_rate_start_date
            and owner.max_quota <= owner.current_quota
        ):
            raise MeasuringInstrumentFlatRateNotStartedYetError(
                f"Flat Rate for device ({serial}) not started yet."
            )

        if (
            measuring_instrument.flat_rate_start_date is None
            and owner.max_quota <= owner.current_quota + measurement_quota
        ):
            raise MeasuringInstrumentQuotaExceededError(
                f"The measurement contains {int(measurement_quota)} hours of data but"
                f" you only have {owner.max_quota - owner.current_quota} hours left."
            )

        return measuring_instrument

    def _validate_upload_does_not_exist_already(
        self, *, upload_f, measuring_instrument, measurement_time
    ):
        # check if upload already exists
        try:
            instance = self.get(
                upload__measuring_instrument=measuring_instrument,
                upload__measurement_time=measurement_time,
            )
        except self.model.DoesNotExist:
            pass
        else:
            raise MeasurementUploadAlreadyExistsException(
                upload=instance.upload,
                f=upload_f,
                measuring_instrument=measuring_instrument,
                start=measurement_time,
                measurement_id=instance.argos_measurement_id,
            )

    def _extract_measurement_file_content_and_create_data_set(
        self,
        measurement_file_obj,
        *,
        measurement,
        creator,
        measuring_instrument=None,
        snapshot_f=None,
        **kwargs,
    ):
        snapshot_f_close = False
        if not snapshot_f:
            snapshot_f, snapshot_f_name = measurement_file_obj.extract_snapshot_file()
            snapshot_f_close = True

        (
            configuration_f,
            configuration_f_name,
        ) = measurement_file_obj.extract_configuration_file()
        (
            tracking_results_f,
            tracking_results_f_name,
        ) = measurement_file_obj.extract_tracking_results_file()

        try:
            (
                counting_results_f,
                counting_results_f_name,
            ) = measurement_file_obj.extract_data_file()
        except ArgosMissingFileException:
            counting_results_f = counting_results_f_name = None

        is_rdp = os.path.splitext(tracking_results_f_name)[1] == ".bin"
        if is_rdp:
            parsed_config = ArgosRdpConfigurationFileParser.parse(tracking_results_f)
            tracking_results_f.seek(0)
        else:
            parsed_config = ArgosXmlConfigurationFileParser.parse(
                configuration_f, configuration_f_name
            )

        kwargs.setdefault("polygons", parsed_config.pd_polygons)
        kwargs.setdefault("port_lines", parsed_config.lines)
        kwargs.setdefault("distances", parsed_config.speed_distances)
        kwargs.setdefault(
            "instrument_config_pitch_angle",
            parsed_config.pitch_angle or DEFAULT_CAMERA_PITCH_ANGLE,
        )

        argos_measurement_upload_class = apps.get_model(
            app_label="measuring", model_name="ArgosMeasurementUpload"
        )
        data_set = measurement.create_data_set(
            measuring_instrument=measuring_instrument,
            snapshot_f=snapshot_f,
            data_source_type=argos_measurement_upload_class.DATA_SOURCE_TYPE,
            directions_valid=False,
            data_start=measurement_file_obj.envelope.time,
            data_end=measurement_file_obj.envelope.end_time,
            **kwargs,
        )
        argos_measurement_upload_class.objects.create(
            data_set=data_set.argos,
            creator=creator,
            measuring_instrument=measuring_instrument,
            measurement_time=measurement_file_obj.envelope.time,
            name=measurement_file_obj.envelope.location,
            argos_file=File(
                measurement_file_obj.file_obj,
                os.path.basename(measurement_file_obj.file_obj.name),
            ),
            tracking_results_file=File(tracking_results_f, tracking_results_f_name),
            counting_results_file=(
                ""
                if counting_results_f is None
                else File(counting_results_f, counting_results_f_name)
            ),
            configuration_file=File(configuration_f, configuration_f_name),
            zip_password=measurement_file_obj.zip_password,
            ui_version=measurement_file_obj.envelope.ui_version,
            detector_version=measurement_file_obj.envelope.detector_version,
            tracking_version=measurement_file_obj.envelope.tracking_version,
            counting_version=measurement_file_obj.envelope.counting_version,
            counting_version_on_upload=measurement_file_obj.envelope.counting_version,
            configuration_parsed=parsed_config,
        )

        # clean up
        if snapshot_f_close:
            snapshot_f.close()
        tracking_results_f.close()
        configuration_f.close()
        if counting_results_f:
            counting_results_f.close()
        measurement_file_obj.close()

        return data_set

    def _validate_measurement_times_match(self, measurement_times):
        sorted_times = sorted(measurement_times, reverse=True)
        two_hours_in_s = 3600 * 2
        for t1, t2 in zip(sorted_times, sorted_times[1:]):
            if (t1 - t2).total_seconds() > two_hours_in_s:
                return False
        return True

    def _parse_envelope(self, f, creator):
        return ArgosMeasurementFileParser.parse_envelope(
            f,
            allow_missing_signature=settings.ARGOS_ALLOW_MISSING_SIGNATURE
            or creator.is_superuser,
        )

    def verify_file_validity(
        self, f: typing.IO, creator, measuring_instrument=None, measurement_quota=0
    ):
        measurement_file_obj = self._parse_envelope(f, creator)
        if measuring_instrument is None:
            measuring_instrument = self._get_measuring_instrument(
                serial=measurement_file_obj.envelope.serial,
                owner=creator.organization,
                user=creator,
                measurement_quota=measurement_quota,
            )
        if not measuring_instrument.is_provision_completed:
            raise MeasuringInstrumentArgosMissingProvision(measuring_instrument)

        self._validate_upload_does_not_exist_already(
            upload_f=f,
            measuring_instrument=measuring_instrument,
            measurement_time=measurement_file_obj.envelope.time,
        )
        # Verify the measurement file: this will decrypt the zip password so we can
        # continue parsing
        measurement_file_obj.verify(
            device_public_key=measuring_instrument.device_public_key,
            server_private_key=measuring_instrument.server_private_key,
        )

        return measurement_file_obj, measuring_instrument

    def import_from_measurement_file(
        self,
        f,
        measurement,
        creator,
        measuring_instrument=None,
        snapshot_f=None,
        detect_pedestrian_intermediate_stations=False,
        counting_status_cb: typing.Callable[[CountingStatus], None] = None,
        import_tracks: bool = True,
        **kwargs,
    ):
        """
        Create measurement data set from ARGOS measurement file.
        """
        measurement_file_obj, measuring_instrument = self.verify_file_validity(
            f, creator, measuring_instrument
        )

        data_set: ArgosMeasurementDataSet = (
            self._extract_measurement_file_content_and_create_data_set(
                measurement_file_obj,
                measurement=measurement,
                creator=creator,
                measuring_instrument=measuring_instrument,
                snapshot_f=snapshot_f,
                **kwargs,
            )
        )

        data_set.argos.update_from_data_source(
            detect_pedestrian_intermediate_stations=detect_pedestrian_intermediate_stations,
            counting_status_cb=counting_status_cb,
        )

        if import_tracks:
            data_set.upload.parse_and_import_tracks()

        # update quota only once when uploading the measurement file
        if measuring_instrument and measuring_instrument.postpaid_enabled:
            Invoice.objects.create(
                measurement=measurement,
                measuring_site=measurement.measuring_site,
                measurement_creator=measurement.creator,
                measurement_owner=measurement.owner,
                data_start=data_set.data_start,
                data_end=data_set.data_end,
                total_hours=data_set.calculate_quota_hours(),
                rate_per_hour=measuring_instrument.postpaid_rate_per_hour,
                currency_code=measuring_instrument.owner.billing_currency,
            )
        elif (
            measuring_instrument and measuring_instrument.not_inside_flatrate_timeframe
        ):
            measuring_instrument.owner.update_quota_from_data_set(data_set)

        measuring_instrument.update_version(data_set.upload.ui_version)
        measuring_instrument.argos_status.update_versions(
            detector_version=measurement_file_obj.envelope.detector_version,
            tracking_version=measurement_file_obj.envelope.tracking_version,
            counting_version=measurement_file_obj.envelope.counting_version,
        )

        if not data_set.directions:
            data_set.update_directions_from_port_lines()
        if data_set.polygons and not data_set.directions_pedestrians_cls:
            data_set.update_pedestrian_polygons_directions_from_polygons()
        return data_set

    def merge_from_measurement_files(
        self, *f_objs, measurement, creator, import_tracks: bool = True
    ):
        measurement_file_objs = []
        measuring_instruments = []
        measurement_times = []
        for f in f_objs:
            measurement_file_obj = self._parse_envelope(f, creator)

            measuring_instrument = self._get_measuring_instrument(
                serial=measurement_file_obj.envelope.serial,
                owner=creator.organization,
                user=creator,
            )

            if not measuring_instrument.is_provision_completed:
                raise MeasuringInstrumentArgosMissingProvision(measuring_instrument)

            # test measuring instruments are unique
            if measuring_instrument in measuring_instruments:
                raise MeasurementCreateDataSetMeasuringInstrumentAlreadyExistsException(
                    measurement=measurement, measuring_instrument=measuring_instrument
                )
            measuring_instruments.append(measuring_instrument)
            self._validate_upload_does_not_exist_already(
                upload_f=f,
                measuring_instrument=measuring_instrument,
                measurement_time=measurement_file_obj.envelope.time,
            )
            # test measurement times match
            measurement_times.append(measurement_file_obj.envelope.time)
            # TODO: might be optimized using bisect to maintain sort order on insert
            if not self._validate_measurement_times_match(measurement_times):
                raise ArgosMeasurementMergeDataSetsMeasurementTimesNotMatch(
                    measurement=measurement, measurement_times=measurement_times
                )
            # Verify the measurement file: this will decrypt the zip password so we can
            # continue parsing
            measurement_file_obj.verify(
                device_public_key=measuring_instrument.device_public_key,
                server_private_key=measuring_instrument.server_private_key,
            )
            measurement_file_objs.append(measurement_file_obj)

        measurement_data_sets = [
            self._extract_measurement_file_content_and_create_data_set(
                measurement_file_obj,
                measurement=measurement,
                creator=creator,
                measuring_instrument=measuring_instrument,
                od_filters=[],
                directions_on_port_lines_change=self.model.DIRECTIONS_INVALIDATE,
            )
            for measurement_file_obj, measuring_instrument in zip(
                measurement_file_objs, measuring_instruments
            )
        ]

        for measuring_instrument, data_set in zip(
            measuring_instruments, measurement_data_sets
        ):
            measuring_instrument.update_version(data_set.upload.ui_version)

        # Assumes that multiple instruments all belong to the same owner
        dataset_with_lowest_hours = min(
            measurement_data_sets, key=lambda x: x.calculate_quota_hours()
        )

        measuring_instrument_with_lowest_rate = min(
            measuring_instruments,
            key=lambda x: (
                x.postpaid_rate_per_hour
                if x.postpaid_rate_per_hour is not None
                else sys.maxsize
            ),
        )

        # Load tracks
        if import_tracks:
            for data_set in measurement_data_sets:
                data_set.upload.parse_and_import_tracks()

        if measuring_instruments[0].postpaid_enabled:
            Invoice.objects.create(
                measurement=measurement,
                measuring_site=measurement.measuring_site,
                measurement_creator=measurement.creator,
                measurement_owner=measurement.owner,
                data_start=dataset_with_lowest_hours.data_start,
                data_end=dataset_with_lowest_hours.get_data_end_forcefully(),
                total_hours=dataset_with_lowest_hours.calculate_quota_hours(),
                rate_per_hour=measuring_instrument_with_lowest_rate.postpaid_rate_per_hour,
                currency_code=measuring_instrument_with_lowest_rate.owner.billing_currency,
                merged_measurement=True,
            )
        elif measuring_instruments[0].not_inside_flatrate_timeframe:
            measuring_instruments[0].owner.update_quota_from_data_set(
                dataset_with_lowest_hours
            )

        return measurement_data_sets

    def import_from_data_file(
        self,
        f: io.BytesIO,  # BytesIO since `botocore` only accepts byte streams
        *,
        measurement: ArgosMeasurement,
        measurement_time,
        validate_measurement_period_matches=False,
        **kwargs,
    ):
        """
        create measurement from ARGOS data file (data only without meta data)
        """
        argos_measurement_counting_results_file_class = apps.get_model(
            app_label="measuring", model_name="ArgosMeasurementCountingResultsFile"
        )

        # This function no longer seems to exist
        if validate_measurement_period_matches:
            measurement.validate_period_matches_for_new_data_set(
                new_data_set_measurement_time=measurement_time
            )
        data_set = measurement.create_data_set(
            data_source_type=argos_measurement_counting_results_file_class.DATA_SOURCE_TYPE,
            data_start=measurement_time,
            **kwargs,
        )
        argos_measurement_counting_results_file_class.objects.create(
            data_set=data_set.argos,
            measurement_time=measurement_time,
            counting_results_file=File(f, ArgosMeasurementFile.DATA_FILE_NAME),
        )
        data_set.argos.update_from_data_source(
            detect_pedestrian_intermediate_stations=not measurement.is_merge
        )

        # update quota only once when uploading the measurement file
        from organizations.models import Organization

        measuring_instrument = kwargs.get("measuring_instrument")
        organization: Organization = (
            getattr(measuring_instrument, "owner", None)
            or measurement.owner
            or measurement.creator.organization
        )

        if measuring_instrument and measuring_instrument.postpaid_enabled:
            Invoice.objects.create(
                measurement=measurement,
                measuring_site=measurement.measuring_site,
                measurement_creator=measurement.creator,
                measurement_owner=measurement.owner,
                data_start=data_set.data_start,
                data_end=data_set.data_end,
                total_hours=data_set.calculate_quota_hours(),
                rate_per_hour=measuring_instrument.postpaid_rate_per_hour,
                currency_code=measuring_instrument.owner.billing_currency,
            )
        elif not measuring_instrument or (
            measuring_instrument.not_inside_flatrate_timeframe
        ):
            organization.update_quota_from_data_set(data_set)

        if not data_set.directions:
            data_set.update_directions_from_port_lines()
        if data_set.polygons and not data_set.directions_pedestrians_cls:
            data_set.update_pedestrian_polygons_directions_from_polygons()
        return data_set

    def generate_from_random_data(self, data_start, data_end, measurement, **kwargs):
        """
        generate measurement from randomly distributed data
        """
        if kwargs.get("directions") is None:
            kwargs["directions"] = list(MeasuringObjectMultiDirection)

        kwargs["data_start"] = data_start
        kwargs["data_end"] = data_end

        direction_ids = range(1, len(kwargs["directions"]) + 1)

        vehicle_classes = kwargs.pop("vehicle_classes", None)
        if vehicle_classes is None:
            vehicle_classes = MeasuringObjectVehicleClass.all_without_groups

        random_data_kwargs = dict(
            adt=kwargs.pop("adt", None),
            speed_mu=kwargs.pop("speed_mu", None),
            speed_sigma=kwargs.pop("speed_sigma", None),
            vehicle_classes=vehicle_classes,
            vehicle_class_weights=kwargs.pop("vehicle_class_weights", None),
            daily_hour_weights=kwargs.pop("daily_hour_weights", None),
            directions=direction_ids,
            track_weights=kwargs.pop("track_weights", None),
            time_frame=kwargs.pop("time_frame", None),
            qualifiers=kwargs.pop("qualifiers", None),
            qualifier_weights=kwargs.pop("qualifier_weights", None),
            microseconds=kwargs.pop("microseconds", True),
        )
        data_set = measurement.create_data_set(**kwargs)
        fields = (
            "timestamp",
            "origin_id",
            "destination_id",
            "vehicle_class",
            "speed",
            "object_id",
        )
        values = generate_random_data(data_start, data_end, **random_data_kwargs)
        data_set.argos.update_data_from_measurement_records(
            [dict(zip(fields, row)) for row in values], is_speed_measured=True
        )
        return data_set

    def update_pedestrian_directions_all(self):
        """
        Only used for migration purposes
        """
        for data_set in self.all():
            if data_set.polygons and not data_set.directions_pedestrians_cls:
                data_set.update_pedestrian_polygons_directions_from_polygons()
                data_set.argos_measurement.set_missing_direction_names_from_port_lines_using_dataset(
                    data_set
                )


class AirGreenMeasurementManager(MeasurementManagerABC):
    _instrument_type = "airgr"

    def create_for_measuring_instrument(
        self, measuring_instrument, coordinates, data_start=None, **kwargs
    ):
        instance = self.create(
            owner=measuring_instrument.owner, coordinates=coordinates, **kwargs
        )

        instance.create_data_set(
            measuring_instrument=measuring_instrument,
            data_start=timezone.now() if data_start is None else data_start,
        )

        return instance

    def get_or_create_for_measuring_instrument(
        self,
        measuring_instrument,
        coordinates,
        data_start=None,
        distance_in_m=50,
        **kwargs,
    ):
        try:
            instance = self.get(
                coordinates__distance_lt=(coordinates, Distance(m=distance_in_m)),
                airgreen_data_sets__measuring_instrument=measuring_instrument,
            )
            created = False
        except self.model.DoesNotExist:
            instance = self.create_for_measuring_instrument(
                measuring_instrument, coordinates, data_start=data_start, **kwargs
            )
            created = True

        return instance, created


class AirGreenMeasurementDataSetManager(MeasurementDataSetManagerABC):
    measurement_rel_name = "airgreen_measurement"

    def create(
        self,
        *,
        measuring_instrument=None,
        data_start=None,
        data_is_speed_measured=False,
        **kwargs,
    ):
        return super().create(
            measuring_instrument=measuring_instrument,
            data_start=data_start,
            data_end=None,
            data_count=0,
            data_is_speed_measured=False,
            validate_unique_measurement_measuring_instrument=True,
            **kwargs,
        )
