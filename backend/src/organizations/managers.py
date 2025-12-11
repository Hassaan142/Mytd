# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from django.db import models


class CustomerManager(models.Manager):
    """
    Custom manager that only filters customer organizations
    """
    def get_queryset(self):
        return super().get_queryset().filter(role=self.model.ROLE_CUSTOMER)


class DistributorManager(models.Manager):
    """
    Custom manager that only filters distributor organizations
    """
    def get_queryset(self):
        return super().get_queryset().filter(role=self.model.ROLE_DISTRIBUTOR)
