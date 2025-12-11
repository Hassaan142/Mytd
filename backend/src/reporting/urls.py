# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from django.urls import path, include
from rest_framework import routers

from reporting import views


app_name = 'reporting'

router = routers.DefaultRouter()
router.register(r'reports', views.ReportViewSet, 'report')
router.register(r'pdf-reports', views.PdfReportViewSet, 'pdf-report')
router.register(r'xls-reports', views.XlsReportViewSet, 'xls-report')

# Wire up our API using automatic URL routing.
urlpatterns = [
    path('', include(router.urls)),
]
