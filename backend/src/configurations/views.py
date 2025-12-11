# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from rest_framework.generics import RetrieveUpdateAPIView

from accounts.permissions import IsAuthenticatedUser
from configurations.models import Configuration
from configurations.serializers import ConfigurationSerializer


class ConfigurationView(RetrieveUpdateAPIView):
    """
    API endpoint that allows user configurations to be viewed and updated.

    retrieve:
    Return the current user's configuration.

    partial_update:
    Change the current user's configuration.
    """
    permission_classes = (IsAuthenticatedUser,)
    serializer_class = ConfigurationSerializer
    http_method_names = ["get", "patch"]

    def get_object(self):
        return Configuration.objects.get(
            user=self.request.user)
