# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from django.urls import path, include

from rest_framework_nested import routers

import measuring.views
from measuring.views import UpdateAirGreenLocationApiView

app_name = "measuring"

router = routers.DefaultRouter()
router.register(
    r"measuring-sites", measuring.views.MeasuringSiteViewSet, "measuring-site"
)
router.register(
    r"measuring-instruments",
    measuring.views.MeasuringInstrumentViewSet,
    "measuring-instrument",
)
router.register(
    r"measurements/argos", measuring.views.ArgosMeasurementViewSet, "argos-measurement"
)
router.register(
    r"measurements/airgreen",
    measuring.views.AirGreenMeasurementViewSet,
    "airgreen-measurement",
)
router.register(r"measurements", measuring.views.MeasurementViewSet, "measurement")

router.register(
    r"failed-measurement-uploads",
    measuring.views.FailedMeasurementUploadsViewSet,
    "failed-measurement-uploads",
)
measuring_instrument_router = routers.NestedSimpleRouter(
    router, r"measuring-instruments", lookup="measuring_instrument"
)
measuring_instrument_router.register(
    r"configurations/argos",
    measuring.views.MeasuringInstrumentNestedArgosConfigurationViewSet,
    basename="measuring-instruments-argos-configurations",
)
measuring_instrument_router.register(
    r"patches",
    measuring.views.MeasuringInstrumentNestedPatchViewSet,
    basename="measuring-instruments-patches",
)
measuring_instrument_router.register(
    r"updates",
    measuring.views.MeasuringInstrumentNestedUpdateViewSet,
    basename="measuring-instruments-updates",
)

argos_measurement_router = routers.NestedSimpleRouter(
    router, r"measurements/argos", lookup="measurement"
)
argos_measurement_router.register(
    r"data-sets",
    measuring.views.ArgosMeasurementNestedDataSetView,
    basename="argos-measurement-data-sets",
)

# Wire up our API using automatic URL routing.
urlpatterns = [
    path("", include(router.urls)),
    path("", include(measuring_instrument_router.urls)),
    path("", include(argos_measurement_router.urls)),
    path(
        "airgreen/<str:serial>/update-location/",
        UpdateAirGreenLocationApiView.as_view(),
        name="measuring-instrument-update-airgreen-location",
    ),
]
