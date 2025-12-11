# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from abc import ABC

from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.db.models import DEFERRED

from utils.django.managers import PolymorphicProxyManager


class ABCModelBase(ABC, models.base.ModelBase):
    pass


class PolymorphicBaseProxyModel(models.Model):

    proxy_content_type = models.ForeignKey(
        ContentType, null=True, editable=False, on_delete=models.CASCADE,
        related_name='+'
    )

    class Meta:
        abstract = True

    objects = PolymorphicProxyManager()

    @classmethod
    def from_db(cls, db, field_names, values):
        assert field_names[1] == 'proxy_content_type_id', \
            "`proxy_content_type` is missing in fields."

        subcls = ContentType.objects.db_manager(db).get_for_id(values[1]).model_class()

        if len(values) != len(cls._meta.concrete_fields):
            values_iter = iter(values)
            values = [
                next(values_iter) if f.attname in field_names else DEFERRED
                for f in cls._meta.concrete_fields
            ]
        new = subcls(*values)
        new._state.adding = False
        new._state.db = db
        return new

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.proxy_content_type = ContentType.objects.get_for_model(
            self, for_concrete_model=False)


