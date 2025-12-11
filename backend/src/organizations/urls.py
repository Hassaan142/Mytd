# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

from django.urls import include, path
from rest_framework import routers

from organizations import views


class CustomerViewSetNoSchema(views.CustomerViewSet):
    schema = None


class DistributorViewSetNoSchema(views.DistributorViewSet):
    schema = None


app_name = "organizations"

router = routers.DefaultRouter()

# duplicated URL patterns
# for Swagger and convenient reverse
router.register(r"organizations", views.OrganizationViewSet, "organization")
router.register(r"customers", views.CustomerViewSet, "customer")
router.register(r"distributors", views.DistributorViewSet, "distributor")

# Wire up our API using automatic URL routing.
urlpatterns = [
    path("", include(router.urls)),
]
