# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import numbers
from collections.abc import Mapping

from django.conf import settings
from django.contrib.gis.geos import Point
from django.utils.datastructures import MultiValueDict
from django.utils.module_loading import import_string
from django.utils.translation import gettext_lazy as _

from rest_framework import serializers


class WriteOnceMixin:
    """Adds support for write once fields to serializers.
    Note: Not working on already declared fields in the serializer

    To use it, specify a list of fields as `write_once_fields` on the
    serializer's Meta:
    ```
    class Meta:
        model = SomeModel
        fields = '__all__'
        write_once_fields = ('collection', )
    ```

    Now the fields in `write_once_fields` can be set during POST (create),
    but cannot be changed afterwards via PUT or PATCH (update).
    Inspired by http://stackoverflow.com/a/37487134/627411.
    """

    def get_extra_kwargs(self):
        extra_kwargs = super().get_extra_kwargs()

        # We're only interested in PATCH/PUT.
        if "update" in getattr(self.context.get("view"), "action", ""):
            return self._set_write_once_fields(extra_kwargs)

        return extra_kwargs

    def _set_write_once_fields(self, extra_kwargs):
        """Set all fields in `Meta.write_once_fields` to read_only."""
        write_once_fields = getattr(self.Meta, "write_once_fields", None)
        if not write_once_fields:
            return extra_kwargs

        if not isinstance(write_once_fields, (list, tuple)):
            raise TypeError(
                "The `write_once_fields` option must be a list or tuple. "
                "Got {}.".format(type(write_once_fields).__name__)
            )

        for field_name in write_once_fields:
            kwargs = extra_kwargs.get(field_name, {})
            kwargs["read_only"] = True
            kwargs["write_only"] = False
            extra_kwargs[field_name] = kwargs

        return extra_kwargs


class CoordinatesField(serializers.DictField):
    """
    Serialize `django.contrib.gis.geos.point.Point` instances

    Unfortunately the generated schema of this field is always `object` without any keys
    and we can't change the schema in a convenient way.
    """

    default_error_messages = {
        "incorrect_type": _(
            "Incorrect type. Expected a dictionary, but got {input_type}"
        ),
        "incorrect_dict_format": _(
            "Incorrect format. Expected keys `longitude` and `latitude`, but got keys {keys}"
        ),
        "incorrect_numbers_format": _(
            "Incorrect format. Expected `longitude` and `latitude` to be numbers."
        ),
    }

    def to_representation(self, obj):
        return dict(zip(("longitude", "latitude"), obj.tuple))

    def to_internal_value(self, data):

        if not isinstance(data, Mapping):
            self.fail("incorrect_type", input_type=type(data).__name__)

        if not set(data.keys()) == {"longitude", "latitude"}:
            self.fail("incorrect_dict_format", keys=str(data.keys()))

        if any(not isinstance(v, numbers.Real) for v in data.values()):
            self.fail("incorrect_numbers_format")

        return Point(
            (
                data["longitude"],
                data["latitude"],
            ),
            srid=4326,
        )


# not working any more since DRF==3.8.1
# class NestedPointSerializer(serializers.Serializer):
#     """
#     Serialize `django.contrib.gis.geos.point.Point` instances
#
#     We use the `NestedPointSerializer` class in favor of the `CoordinatesField` because it
#     creates a clean schema and consequently feels more drf-like.
#     """
#
#     longitude = serializers.FloatField(source='x')
#     latitude = serializers.FloatField(source='y')
#
#     def to_internal_value(self, data):
#         kwargs = super().to_internal_value(data)
#         return Point(srid=4326, **kwargs)


class SerializerContextRequestAuthStatusMixin:
    """
    Mixin for `rest_framework.serializers.Serializer` class for convenient
    access to `self.context['request'].auth`
    """

    @property
    def request(self):
        return self.context.get("request", None)


class QueryParameterSerializer(serializers.Serializer):
    # Only a scenario in local dev when using serializers in local-dev envs
    parser_class_module_string = getattr(settings, "REST_CUSTOM_SETTINGS", {}).get(
        "DEFAULT_QUERY_PARAMETER_PARSER_CLASS"
    )
    parser_class = (
        import_string(parser_class_module_string)
        if parser_class_module_string
        else None
    )

    def __init__(self, instance=None, query_params=None, **kwargs):
        super(QueryParameterSerializer, self).__init__(
            instance=instance,
            data=self.get_data_from_query_params(query_params),
            **kwargs,
        )

    def get_parser(self):
        return self.parser_class()

    def get_data_from_query_params(self, params: MultiValueDict):
        if params is None:
            return params
        parser = self.get_parser()
        parsed_params = MultiValueDict(parser.parse(dict(params)))
        data = {}

        for key in parsed_params:
            get_value_from_query_params = getattr(
                self, f"get_{key}_from_query_params", None
            )
            if get_value_from_query_params:
                data[key] = get_value_from_query_params(parsed_params)
            else:
                data[key] = parsed_params[key]
        return data


def serializer_class_factory(
    serializer_class,
    name_suffix=None,
    name_prefix=None,
    fields=None,
    append=None,
    exclude=None,
    ready_only_fields=None,
    ready_only_append=None,
    read_only_fields_exclude=None,
):
    assert (
        "name_suffix" or "name_prefix"
    ), "You must at lease provide one of `name_suffix` or `name_prefix`"

    if name_prefix is None:
        name_prefix = ""
    if name_suffix is None:
        name_suffix = ""

    original_fields = serializer_class.Meta.fields
    original_read_only_fields = serializer_class.Meta.read_only_fields
    model = serializer_class.Meta.model

    if fields is None:
        fields = original_fields
    if exclude is None:
        exclude = []
    if append is None:
        append = []
    if ready_only_fields is None:
        ready_only_fields = original_read_only_fields
    if read_only_fields_exclude is None:
        read_only_fields_exclude = []
    if ready_only_append is None:
        ready_only_append = []

    new_fields = [f for f in original_fields if f in fields and f not in exclude]
    new_fields += [f for f in append if f not in new_fields]

    new_read_only_fields = [
        f
        for f in original_read_only_fields
        if f in ready_only_fields and f not in read_only_fields_exclude
    ]
    new_read_only_fields += [
        f for f in ready_only_append if f not in new_read_only_fields
    ]

    meta_class = type(
        "Meta",
        (serializer_class.Meta,),
        {
            "model": model,
            "fields": new_fields,
            "read_only_fields": new_read_only_fields,
        },
    )

    return type(
        f"{name_prefix}{model.__name__}{name_suffix}Serializer",
        (serializer_class,),
        {"Meta": meta_class},
    )
