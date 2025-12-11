# -*- coding: utf-8 -*-
"""
mytd2 URL Configuration for admin app

"""

from __future__ import annotations

from django.contrib import admin
from django.urls import path

urlpatterns = [
    path('', admin.site.urls),
]
