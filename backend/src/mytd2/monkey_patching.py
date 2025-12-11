# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import collections
from datetime import datetime

from celery import signals
from django.apps import AppConfig
from django.conf import settings
from django.db.models import DateField, DateTimeField, TimeField
from django.db.models.functions.datetime import TruncBase
from django.utils.module_loading import import_string

from mytd2.celery.celery import app
from mytd2.celery.compat import proto2_to_proto1
from utils.aws.credentials import aws_secrets_manager_get_or_create_secret
from utils.user_tasks.signals import user_task_cancel


def monkey_patch_geodjango_exact_lookups():
    # Monkey patch GeoDjango `exact` and `same_as` lookups:
    # We deal with GEOGRAPHY types exclusively within the project.
    # GEOGRAPHY types don't support the '~=' operator
    # (https://postgis.net/docs/PostGIS_Special_Functions_Index.html#PostGIS_TypeFunctionMatrix). # noqa
    # Unfortunately, GeoDjango uses the `~=` operator as a default
    # for `exact` and `same_as` lookups.
    # This causes exceptions during unique checks on a model with a GEOGRAPHY type
    # field and a unique constraint enforced on it.
    # As a consequence, we monkey patch the lookups, so that the '=' operator is used.
    # Further reading on the operators:
    # https://gis.stackexchange.com/questions/223342/what-does-it-mean-when-st-equals-returns-false-and-returns-true # noqa
    # http://revenant.ca/www/postgis/workshop/indexing.html

    from django.contrib.gis.db.backends.postgis.operations import (
        BILATERAL,
        PostGISOperations,
        PostGISOperator,
    )

    PostGISOperations.gis_operators["exact"] = PostGISOperator(
        op="=", geography=True, raster=BILATERAL
    )
    PostGISOperations.gis_operators["same_as"] = PostGISOperator(
        op="=", geography=True, raster=BILATERAL
    )


def monkey_patch_drf_validate():
    # Monkey patch DRFs validation behaviour to re-activate dropped support for
    # `Model.clean()`
    # http://www.django-rest-framework.org/topics/3.0-announcement/#differences-between-modelserializer-validation-and-modelform # noqa
    from rest_framework import serializers

    def nested_clean_model(model, attrs):
        for field in list(attrs):
            rel_model = model._meta.get_field(field).related_model
            if rel_model is not None and isinstance(attrs[field], collections.Mapping):
                nested_clean_model(rel_model, attrs.pop(field))

        instance = model(**attrs)
        instance.clean()

    def model_clean_validate(self, attrs):
        model_fields = [f.name for f in self.Meta.model._meta.get_fields()]
        nested_clean_model(
            self.Meta.model, {k: v for k, v in attrs.items() if k in model_fields}
        )
        return attrs

    serializers.ModelSerializer.validate = model_clean_validate


def monkey_patch_postgresql_get_connection_params():
    # load postgres credentials dynamically from AWS SecretManager
    if not settings.AWS_SECRET_POSTGRES:
        return

    from django.db.backends.postgresql.base import DatabaseWrapper

    rds_params = aws_secrets_manager_get_or_create_secret(
        settings.AWS_SECRET_POSTGRES,
        default={
            "username": settings.DATABASES["default"]["USER"],
            "host": settings.DATABASES["default"]["HOST"],
            "port": settings.DATABASES["default"]["PORT"],
            "password": settings.DATABASES["default"]["PASSWORD"],
        },
        json_value=True,
    )

    get_connection_params_orig = DatabaseWrapper.get_connection_params

    def get_connection_params(self):
        params = get_connection_params_orig(self)
        params["user"] = rds_params["username"]
        params["host"] = rds_params["host"]
        params["port"] = rds_params["port"]
        params["password"] = rds_params["password"]
        return params

    DatabaseWrapper.get_connection_params = get_connection_params


def monkey_patch_postgresql_datetime_trunc_sql_and_trunc_base_convert_value():
    # https://code.djangoproject.com/ticket/29884#ticket
    from django.db.backends.postgresql.operations import DatabaseOperations

    datetime_trunc_sql_orig = DatabaseOperations.datetime_trunc_sql

    def datetime_trunc_sql(self, lookup_type, sql, params, tzname):
        return self._convert_sql_to_tz(
            *datetime_trunc_sql_orig(self, lookup_type, sql, params, tzname), tzname
        )

    def convert_value(self, value, expression, connection):
        if isinstance(self.output_field, DateTimeField):
            if settings.USE_TZ:
                if value is None:
                    raise ValueError(
                        "Database returned an invalid datetime value. "
                        "Are time zone definitions for your database installed?"
                    )
                if hasattr(connection.ops, "convert_datetimefield_value"):
                    value = connection.ops.convert_datetimefield_value(value)
        elif isinstance(value, datetime):
            if isinstance(self.output_field, DateField):
                value = value.date()
            elif isinstance(self.output_field, TimeField):
                value = value.time()
        return value

    DatabaseOperations.datetime_trunc_sql = datetime_trunc_sql
    TruncBase.convert_value = convert_value


def monkey_patch_django_content_file_class():
    from django.core.files import base

    content_file_init = base.ContentFile.__init__

    def content_file_init_not_allow_str(self, content, *args, **kwargs):
        if isinstance(content, str):
            raise AttributeError(
                "Due to a django storages bug only `str` is allowed as `content`"
                " argument for the `ContentFile` class. Please encode `content` to byte"
                " string. For more information see"
                " https://github.com/jschneier/django-storages/issues/708."
            )
        content_file_init(self, content, *args, **kwargs)

    # base.ContentFile.__init__ = content_file_init_not_allow_str


def create_user_task_wrapper(sender=None, body=None, **kwargs):
    from user_tasks.models import UserTaskStatus
    from user_tasks.signals import create_user_task
    from user_tasks.tasks import UserTaskMixin

    try:
        task_class = import_string(sender)
    except ImportError:
        return
    if issubclass(task_class.__class__, UserTaskMixin):
        body = (
            body
            if app.conf.task_protocol == 1
            else proto2_to_proto1(body, kwargs.get("headers", {}))
        )
        if "id" in body and UserTaskStatus.objects.filter(task_id=body["id"]).exists():
            # Fix bug in django-user-tasks, which duplicates UserTaskStatus objects
            return

        return create_user_task(sender, body)


def monkey_patch_user_tasks_before_task_publish_signal_handler():
    """
    `django-user-tasks` library expects celery message protocol version 1 for the
    `create_user_task` signal handler.
    See: https://github.com/openedx/django-user-tasks/issues?q=is%3Aopen+is%3Aissue
    As a workaround we use a wrapper that converts the message protocol from
    version 1 to version 2 and eventually calls the original handler.
    """
    from user_tasks.signals import create_user_task

    signals.before_task_publish.disconnect(create_user_task)
    # signals.before_task_publish.connect(create_user_task_wrapper)


def monkey_patch_user_task_status_model():
    from user_tasks.models import UserTaskStatus

    original_cancel = UserTaskStatus.cancel

    def new_cancel(self, *args, **kwargs):
        result = original_cancel(self, *args, **kwargs)
        user_task_cancel.send_robust(sender=self.__class__, status=self)
        return result

    # Replace the original cancel method with the new one
    UserTaskStatus.cancel = new_cancel


# def monkey_patch_celery_send_before_task_publish_and_after_task_publish__eager_mode():
#     # See https://github.com/celery/celery/issues/3864
#     old_build_tracer = celery.app.trace.build_tracer
#
#     def build_tracer_patched(name, task, *args, **kwargs):
#         # check for having before_task_publish and after_task_publish
#         before_task_publish_receivers = signals.before_task_publish.receivers
#         after_task_publish_receivers = signals.after_task_publish.receivers
#         # handlers for signals before_task_publish and after_task_publish
#         send_before_task_publish = signals.before_task_publish.send
#         send_after_task_publish = signals.after_task_publish.send
#         # get actual trace_task_function
#         old_trace_task = old_build_tracer(name, task, *args, **kwargs)
#
#         def trace_task_patched(uuid, args, kwargs, request=None):
#             # there might be more parameters, I just write which I need
#             body = {
#                 "id": uuid,
#                 "args": args,
#                 "kwargs": kwargs,
#             }
#             if before_task_publish_receivers:
#                 send_before_task_publish(sender=task.name, body=body)
#             if after_task_publish_receivers:
#                 send_after_task_publish(sender=task.name, body=body)
#
#             return old_trace_task(uuid, args, kwargs, request)
#
#         return trace_task_patched
#
#     celery.app.trace.build_tracer = build_tracer_patched


def monkey_patch_user_tasks_library():
    monkey_patch_user_tasks_before_task_publish_signal_handler()
    # monkey_patch_celery_send_before_task_publish_and_after_task_publish_in_eager_mode()
    monkey_patch_user_task_status_model()


class MonkeyPatchingAppConfig(AppConfig):
    """
    App config used for monkey patching only.
    This is the only reasonable hook Django provides for these kind of things
    after settings have been loaded.
    """

    name = "mytd2.monkey_patching"

    def ready(self):
        monkey_patch_postgresql_get_connection_params()
        monkey_patch_postgresql_datetime_trunc_sql_and_trunc_base_convert_value()
        monkey_patch_geodjango_exact_lookups()
        # monkey_patch_drf_validate()
        monkey_patch_django_content_file_class()
        monkey_patch_user_tasks_library()
