# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import datetime
import enum
import json
import typing
from abc import abstractmethod, ABCMeta
from dataclasses import asdict

from django.core.checks import Error
from django.db import models

__all__ = [
    "DjangoEnumFieldEnum",
    "DjangoEnumField",
    "DataClassJsonField",
    "ExpiryFileField",
    "ExpiryFileFieldFile",
]

from django.db.models.fields.files import FieldFile

from django.db.models.query_utils import DeferredAttribute
from django.utils import timezone

CREATED_AT_FIELD_NAMES = ["created_at", "uploaded_at"]

TTLType = typing.Union[datetime.timedelta, typing.Callable[[], datetime.timedelta]]


def get_created_at_field_name(model: typing.Type[models.Model]) -> typing.Optional[str]:
    model_field_names = model._meta._non_pk_concrete_field_names
    for field_name in CREATED_AT_FIELD_NAMES:
        if field_name in model_field_names:
            return field_name


class DjangoFieldStrIntEnumMeta(enum.EnumMeta):
    """
    Meta class for Enums used in Django Integer fields
    Behaves like a string for human readable API serialization
    but serializes as int in the database
    """

    def __new__(metacls, cls, bases, classdict):
        enum_class = super().__new__(metacls, cls, bases, classdict)
        for i, enum_member in enumerate(enum_class.__members__.values()):
            enum_member._int_value_ = i
            enum_class._value2member_map_[i] = enum_member

        # add special member ALL
        if enum_class.__members__:
            all_member = str.__new__(enum_class, "ALL")
            all_member._name_ = "ALL"
            all_member._value_ = "ALL"
            all_member._int_value_ = 255
            all_member.__objclass__ = enum_class
            all_member.__init__()
            enum_class._value2member_map_["ALL"] = all_member
            enum_class._member_map_["ALL"] = all_member

        enum.unique(enum_class)
        return enum_class


class DjangoEnumFieldEnum(str, enum.Enum, metaclass=DjangoFieldStrIntEnumMeta):
    """
    Enum class to be used in DjangoEnumField
    """

    @property
    def int_value(self):
        return self._int_value_

    def __int__(self):
        return self._int_value_

    def __str__(self):
        return self._value_

    @classmethod
    def has_value(cls, value):
        return value in cls._value2member_map_


class DjangoEnumField(models.PositiveSmallIntegerField):
    enum_class: DjangoFieldStrIntEnumMeta = None

    def __init__(self, *args: object, **kwargs: object):
        assert issubclass(
            self.enum_class, DjangoEnumFieldEnum
        ), "`{}.enum_class` is either None or not a subclass of {}.".format(
            self.__class__.__name__, DjangoEnumFieldEnum.__name__
        )
        super().__init__(*args, **kwargs)
        if not self.choices:
            self.choices = [
                (
                    d,
                    d.name.replace("_", " ").capitalize(),
                )
                for d in self.enum_class
            ]

    def from_db_value(self, value, expression, connection):
        if value is None:
            return value
        return self.enum_class(value)

    def to_python(self, value):
        if isinstance(value, self.enum_class):
            return value

        if value is None:
            return value

        return self.enum_class(value)

    def get_prep_value(self, value):
        if value is None:
            return None

        assert isinstance(
            value, self.enum_class
        ), "Value should be an instance of {0}".format(self.enum_class.__name__)
        assert (
            value != self.enum_class.ALL
        ), "Value should be an instance of {0} and not {0}.ALL.".format(
            self.enum_class.__name__
        )

        return value.int_value


class DataClassJsonField(models.JSONField, metaclass=ABCMeta):

    @property
    @abstractmethod
    def data_class(self):
        pass

    def from_db_value(self, value, expression, connection):
        if value is None:
            return value
        return self.data_class(**json.loads(value))

    def to_python(self, value):
        if isinstance(value, self.data_class):
            return value

        if value is None:
            return value

        return self.data_class(**value)

    def get_prep_value(self, value):
        if value is None:
            return None
        if isinstance(value, self.data_class):
            return super().get_prep_value(asdict(value))
        return super().get_prep_value(value)


class ExpiryFileFieldFile(FieldFile):
    """
    This class is strictly the same as FieldFile, it just has an extra method that access the structure of the model
    to determine whether the actual file inside this field file is expired or not.

    If you are keen on understanding how it works, check out `django.db.models.fields.files.FileDescriptor.__get__`
    method that generates the FieldFile object for an instance. By setting `attr_class` to `ExpiryFileFieldFile` in
    `ExpiryFileField`, we basically direct the `FileDescriptor` to create `ExpiryFileFieldFile` instead of `FieldFile`
    when the data is for an instance is being loaded.
    """

    @property
    def has_expired(self) -> bool:
        instance = self.instance
        field: ExpiryFileField = self.field
        # We have a check to ensure that the model has this field, so we will let this getattr raise an error because
        # something went really wrong if the instance does not have a non-relational concrete field with a name that is
        # one of CREATED_AT_FIELD_NAMES
        instance_created_at: datetime.datetime = getattr(
            instance, field.model_created_at_field_name
        )
        # Should be avoided but still possible
        if instance_created_at and instance_created_at < timezone.now() - field.ttl:
            return True
        return False


class ExpiryFileField(models.FileField):
    attr_class = ExpiryFileFieldFile

    ttl: datetime.timedelta
    _model_created_at_field_name: str = None

    def __init__(
        self,
        verbose_name=None,
        name=None,
        upload_to="",
        storage=None,
        ttl: TTLType = datetime.timedelta(days=30),
        **kwargs,
    ):
        self.ttl = ttl
        super().__init__(
            verbose_name=verbose_name,
            name=name,
            upload_to=upload_to,
            storage=storage,
            **kwargs,
        )

    @property
    def model_created_at_field_name(self) -> typing.Optional[str]:
        """
        Kind of like cached property but model might not be available when the field is accessed outside a
        model definition si we allow room for this property to be gracefully None.
        """
        if self._model_created_at_field_name:
            return self._model_created_at_field_name

        if hasattr(self, "model"):
            self._model_created_at_field_name = get_created_at_field_name(self.model)
            return self._model_created_at_field_name

    def deconstruct(self):
        name, path, args, kwargs = super().deconstruct()
        kwargs["ttl"] = self.ttl
        return name, path, args, kwargs

    def check(self, **kwargs):
        errors = super().check(**kwargs)
        errors.extend(self._check_parent_has_created_at_field(**kwargs))
        return errors

    def _check_parent_has_created_at_field(self, **kwargs):
        # Make sure a created_at field exists on the parent model
        if not self.model_created_at_field_name:
            return [
                Error(
                    "ExpiryFileField requires a created-at field (named one of [{}]) to be set in the model "
                    "where the ExpiryFileField was used.".format(
                        CREATED_AT_FIELD_NAMES,
                    ),
                    obj=self,
                    id="utils.django.fields.E001",
                )
            ]

        # Ensure the created-at field is DateTime field
        parent_created_at_field_attribute: DeferredAttribute = getattr(
            self.model, self.model_created_at_field_name
        )
        if not isinstance(
            parent_created_at_field_attribute.field,
            (models.DateTimeField, models.DateField),
        ):
            return [
                Error(
                    "Created-at field '{}' of model '{}' must be either DateField or DateTimeField.".format(
                        self.model_created_at_field_name, self.model.__name__
                    ),
                    obj=self,
                    id="utils.django.fields.E002",
                )
            ]
        return []
