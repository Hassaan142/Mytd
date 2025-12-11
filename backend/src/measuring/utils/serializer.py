import datetime

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from utils.drf.serializers import QueryParameterSerializer


class QueryParameterSerializerWithStartEndMixin(QueryParameterSerializer):
    start = serializers.DateTimeField(write_only=True, allow_null=True, required=False)
    end = serializers.DateTimeField(write_only=True, allow_null=True, required=False)

    def validate(self, attrs):
        start = attrs.get("start", None)
        end = attrs.get("end", None)
        if start is not None and end is not None:
            if start > end:
                raise serializers.ValidationError(
                    _("Start must not be greater than end.")
                )
            if (end - start) > datetime.timedelta(days=7):
                raise serializers.ValidationError(
                    _("Start/end range must not be greater than 7 days.")
                )
        return attrs
