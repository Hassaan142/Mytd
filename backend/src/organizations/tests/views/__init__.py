# -*- coding: utf-8 -*-
from collections import OrderedDict

from django.contrib.auth import get_user_model
from rest_framework.reverse import reverse
from rest_framework.test import APITestCase

from organizations.models import Distributor, Customer
from organizations.tests.views.helpers import build_organization_url, get_nested_user_serialization, \
    get_organization_serialization


class OrganizationsAPITests(APITestCase):

    def _build_organization_url(self, *args, **kwargs):
        return build_organization_url(*args, **kwargs)

    def _get_user_serialization(self, *args, **kwargs):
        return get_nested_user_serialization(*args, **kwargs)

    def _get_organization_serialization(self, *args, **kwargs):
        return get_organization_serialization(*args, **kwargs)