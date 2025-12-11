# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import collections

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from organizations.models import Distributor


def get_default_distributor_data(model, settings_conf, attr):
    data = getattr(settings_conf, attr, None)
    if (
        data is None
        or not isinstance(data, collections.abc.Mapping)
        or not data.get("master_data_id", None)
    ):
        raise ImproperlyConfigured(
            "`{}` is either not defined in `{}`, not an instance of "
            "`collections.Mapping` or does not contain the `master_data_id` key.".format(
                attr, settings_conf.SETTINGS_MODULE
            )
        )
    fields = [f.name for f in model._meta.get_fields()]
    return {field: value for field, value in data.items() if field in fields}


def update_default_distributor(model, *args, **kwargs):
    model = model or Distributor
    data = get_default_distributor_data(model, *args, **kwargs)
    model.objects.filter(master_data_id=data["master_data_id"]).update(**data)


def get_default_distributor():
    default_master_data_id = get_default_distributor_data(
        Distributor, settings, "ORGANIZATIONS_DEFAULT_DISTRIBUTOR_DATA"
    )["master_data_id"]
    try:
        return Distributor.objects.get(master_data_id=default_master_data_id)
    except Distributor.DoesNotExist:
        raise ImproperlyConfigured(
            "Default `Distributor` object with master data id `{}` does not exist. "
            "Please run a data migration to provide the object or change the `ORGANIZATIONS_DEFAULT_DISTRIBUTOR_DATA`"
            "setting in {}.".format(default_master_data_id, settings.SETTINGS_MODULE)
        )


def is_default_distributor(distributor: Distributor):
    default_master_data_id = get_default_distributor_data(
        Distributor, settings, "ORGANIZATIONS_DEFAULT_DISTRIBUTOR_DATA"
    )["master_data_id"]
    return distributor.master_data_id == default_master_data_id
