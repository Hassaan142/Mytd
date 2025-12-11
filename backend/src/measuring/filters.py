from django_filters import rest_framework as filters
from measuring.models import Measurement


class MeasurementFilter(filters.FilterSet):
    date = filters.DateTimeFromToRangeFilter(field_name="data_sets__data_start")

    class Meta:
        model = Measurement
        fields = ["measuring_site", "owner", "date"]
