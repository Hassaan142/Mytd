# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from django.urls import path, include

from rest_framework import routers
from rest_framework_simplejwt.views import TokenRefreshView

from accounts import views
from accounts.views import MyTokenObtainPairView

router = routers.DefaultRouter()
router.register(r"users", views.UserViewSet)
router.register(r"groups", views.GroupViewSet)
router.register(r"system-info", views.SystemInfoViewSet, basename="system-info")

app_name = "accounts"

# Wire up our API using automatic URL routing.
urlpatterns = [
    path("token/", MyTokenObtainPairView.as_view(), name="token-obtain-pair"),
    path("token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("token/for-user/", views.JSONWebTokenForUser.as_view(), name="token-for-user"),
    path("", include(router.urls)),
]
