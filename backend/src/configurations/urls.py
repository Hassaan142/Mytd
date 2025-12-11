# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from django.urls import path

from configurations.views import ConfigurationView

app_name = 'configurations'

urlpatterns = [
    path('configuration/', ConfigurationView.as_view(), name='configuration-detail'),
]
