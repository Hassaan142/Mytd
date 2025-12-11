# -*- coding: utf-8 -*-
from __future__ import annotations

from django.db.models import Case, Count, Q, QuerySet, When
from django.utils.functional import cached_property


class MeasuringSiteQuerySet(QuerySet):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._download_static_map = False
        self._download_address = False

    def create(self, **kwargs):
        kwargs.setdefault("download_static_map", self._download_static_map)
        kwargs.setdefault("download_address", self._download_address)
        return super().create(**kwargs)

    def get_or_create(self, defaults=None, **kwargs):
        # workaround to allow `download_static_map` switch for get_or_create
        if hasattr(defaults, "pop"):
            self._download_static_map = defaults.pop("download_static_map", False)
            self._download_address = defaults.pop("download_address", False)
        ret = super().get_or_create(defaults, **kwargs)
        self._download_static_map = False
        self._download_address = False
        return ret


class MeasuringInstrumentQuerySet(QuerySet):
    @cached_property
    def _configurations_relations(self):
        configurations_prefix = "_configurations"
        return {
            f.related_name[: -len(configurations_prefix)]: f.related_name
            for f in self.model._meta.get_fields()
            if hasattr(f, "related_name")
            and f.related_name
            and f.related_name.endswith(configurations_prefix)
        }

    def add_number_of_configurations_for_owner(
        self, owner, *, name="number_of_configurations"
    ):
        case_conditions = []
        for instrument_type, relation_name in self._configurations_relations.items():
            condition = When(
                instrument_type=instrument_type,
                then=Count(
                    relation_name,
                    filter=Q(
                        **{
                            f"{relation_name}__creator__organization_id": getattr(
                                owner, "id", owner
                            )
                        }
                    ),
                ),
            )
            case_conditions.append(condition)

        return self.annotate(**{name: Case(*case_conditions)})
