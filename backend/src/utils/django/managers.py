# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from django.contrib.contenttypes.models import ContentType
from django.db import models


class PolymorphicProxyManager(models.Manager):
    def get_queryset(self):
        qs = super().get_queryset()

        if self.model._meta.proxy:
            # .try/except workaround in case the database has not been setup thus the
            # ContentType does not exist. Especially because of class based vies where a
            # queryset can be declared at class level this function gets called before run time and
            # causes an exception.
            try:
                ct = ContentType.objects.get_for_model(
                    self.model, for_concrete_model=False)
                qs = qs.filter(proxy_content_type=ct)
            except:
                pass

        return qs
