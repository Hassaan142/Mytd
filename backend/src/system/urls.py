# -*- coding: utf-8 -*-

from __future__ import annotations

from django.urls import include, path
from rest_framework_nested import routers

import system.views

app_name = "system"

router = routers.DefaultRouter()
router.register(r"argos-releases", system.views.ArgosReleaseViewSet, "argos-release")
router.register(r"patches", system.views.PatchViewSet, "patch")
router.register(r"updates", system.views.UpdateViewSet, "update")

urlpatterns = [
    path("", include(router.urls)),
    path(
        "test-celery/mail/",
        system.views.CeleryMailTestView.as_view(),
        name="celery-test-mail",
    ),
    path(
        "test-celery/sleep/",
        system.views.CelerySleepTestView.as_view(),
        name="celery-test-sleep",
    ),
    path("system-info/", system.views.SystemInfoAPIView.as_view(), name="system-info"),
    path(
        "silk-requests/<uuid:id>/",
        system.views.SilkRequestDetailAPIView.as_view(),
        name="silk-request-detail",
    ),
]
