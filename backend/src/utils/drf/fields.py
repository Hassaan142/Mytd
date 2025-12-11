# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from abc import abstractmethod, ABCMeta
from dataclasses import asdict
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.utils.translation import gettext_lazy as _
from pydantic import ValidationError
from rest_framework import serializers
from rest_framework.fields import ImageField, CharField, JSONField
from rest_framework.relations import HyperlinkedIdentityField

from utils.django.validators import FrequencyValidator


class NoKwargsHyperlinkedIdentityField(HyperlinkedIdentityField):
    def get_url(self, obj, view_name, request, fmt):
        return self.reverse(view_name, kwargs={}, request=request, format=fmt)


class ImageFromCacheField(ImageField):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.default_error_messages["invalid"] = _(
            "The submitted key does not point to a valid file."
        )

    def to_internal_value(self, data):
        value = cache.get(data)
        if value is None:
            self.fail("invalid")
        return super().to_internal_value(ContentFile(value, name="dummy.jpg"))


class ImagePathField(ImageField):
    default_error_messages = ImageField.default_error_messages
    default_error_messages["not_exists"] = _("The file does not exist.")

    def to_internal_value(self, data):
        try:
            f = default_storage.open(data, "rb")
        except IOError:
            self.fail("not_exists")
        return super().to_internal_value(f)

    def to_representation(self, value):
        if not value:
            return None
        return value.name


class FrequencyField(CharField):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        validator = FrequencyValidator()
        self.validators.append(validator)

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        if value.isdigit():
            value = value + "T"
        return value


class DataClassJsonField(JSONField, metaclass=ABCMeta):
    @property
    @abstractmethod
    def data_class(self):
        pass

    @property
    @abstractmethod
    def data_class_error_messages(self):
        pass

    def to_internal_value(self, data):
        value = super(DataClassJsonField, self).to_internal_value(data)
        try:
            return self.data_class(**value)
        except (TypeError, ValidationError):
            # TODO: -HAA: Forward exception message here?
            raise serializers.ValidationError(
                self.data_class_error_messages["invalid"], code="invalid"
            )

    def to_representation(self, value):
        return super().to_representation(asdict(value))
