# -*- coding: utf-8 -*-
"""
mytd2 URL Configuration for API endpoints

"""

from __future__ import annotations

from django.conf import settings
from django.urls import path, include, re_path
from drf_yasg import openapi
from drf_yasg.views import get_schema_view
from rest_framework import permissions

from mytd2.api.views import tus_hook
from utils.aws.iot import aws_iot_http_confirm_decorator

handler500 = "rest_framework.exceptions.server_error"
handler400 = "rest_framework.exceptions.bad_request"
handler404 = "mytd2.api.views.not_found"
handler403 = "mytd2.api.views.permission_denied"


schema_view = get_schema_view(
    openapi.Info(
        title="Mytrafficdata2 REST API",
        default_version="v1",
    ),
    public=settings.ENVIRONMENT_KEY == "local-dev",
    permission_classes=(permissions.AllowAny,),
)

urlpatterns = [
    re_path(
        r"^swagger(?P<format>\.json|\.yaml)$",
        schema_view.without_ui(cache_timeout=0),
        name="schema-json",
    ),
    path(
        "",
        aws_iot_http_confirm_decorator(schema_view.with_ui("swagger", cache_timeout=0)),
        name="schema-swagger-ui",
    ),
    path("v1/", include("mytd2.api.urls_v1")),
    path("tus/", tus_hook),
]
