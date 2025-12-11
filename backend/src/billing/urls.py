# -*- coding: utf-8 -*-

from __future__ import annotations

from django.urls import path, include
from rest_framework_nested import routers

import billing.views

app_name = "billing"

router = routers.DefaultRouter()
router.register(r"invoices", billing.views.InvoicesViewSet, "invoice")

urlpatterns = [
    path("", include(router.urls)),
]
