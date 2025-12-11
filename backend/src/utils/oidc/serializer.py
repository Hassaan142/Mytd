from rest_framework import serializers


class OidcCallbackSerializer(serializers.Serializer):
    redirect_uri = serializers.URLField()
