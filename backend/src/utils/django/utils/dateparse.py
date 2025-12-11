# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from django.utils import timezone
from django.utils.dateparse import parse_datetime


def parse_datetime_aware(value):
    value = parse_datetime(value)
    if not timezone.is_aware(value):
        value = timezone.make_aware(value)
    return value
