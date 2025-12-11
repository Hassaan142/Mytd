# -*- coding: utf-8 -*-

from __future__ import annotations

from rest_framework.routers import SimpleRouter
from django.urls import path, include

from mytd2.api.views import (
    UserTasksStatusViewSet,
)
from system.views import CeleryMailTestView, CelerySleepTestView

app_name = "v1"

urlpatterns = (
    path("accounts/", include("accounts.urls")),
    path("configurations/", include("configurations.urls")),
    path("organizations/", include("organizations.urls")),
    path("measuring/", include("measuring.urls")),
    path("reporting/", include("reporting.urls")),
    path("system/", include("system.urls")),
    path("billing/", include("billing.urls")),
    path("oidc/", include("utils.oidc.urls")),
)

user_tasks_router = SimpleRouter()
user_tasks_router.register(r"tasks", UserTasksStatusViewSet, basename="usertaskstatus")

urlpatterns += tuple(user_tasks_router.urls)
