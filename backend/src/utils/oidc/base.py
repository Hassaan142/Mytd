import requests
from django.conf import settings


def get_oidc_redirect_uri(oidc_provider_id: str):
    return settings.OIDC_PROVIDER_REDIRECT_URI_TEMPLATE.format(oidc_provider_id)


def get_openid_config(discovery_url: str):
    response = requests.get(discovery_url)
    return response.json()
