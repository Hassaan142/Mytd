# -*- coding: utf-8 -*-
"""
Django settings for mytd2 project (API).
"""

from __future__ import annotations

import datetime

from corsheaders.defaults import default_headers

from accounts.token_claims import JwtClaims
from mytd2.settings_base import *  # noqa

# Application definition
INSTALLED_APPS += [  # noqa
    # third party
    "rest_framework",
    "rest_framework.authtoken",
    "rest_framework_simplejwt",
    "drf_yasg",
]

MIDDLEWARE.insert(0, "corsheaders.middleware.CorsMiddleware")  # noqa

# django-rest-framework settings
# http://www.django-rest-framework.org/api-guide/settings/
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": (
        "utils.drf.renderers.CamelCaseJSONRenderer",
        # 'rest_framework.renderers.JSONRenderer',
    ),
    "DEFAULT_PARSER_CLASSES": (
        "utils.drf.parsers.CamelCaseJSONParser",
        # 'rest_framework.parsers.JSONParser',
    ),
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "accounts.authentication.JSONWebTokenAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("accounts.permissions.IsAuthenticatedUser",),
    "DEFAULT_VERSIONING_CLASS": "rest_framework.versioning.NamespaceVersioning",
    "DEFAULT_VERSION": "v1",
    "DEFAULT_FILTER_BACKENDS": [
        "utils.drf.filter_backends.CamelCaseToSnakeCaseFilterBackend",
        "utils.drf.filter_backends.CamelCaseToSnakeCaseOrderingFilter",
    ],
    "EXCEPTION_HANDLER": "mytd2.api.exceptions.custom_exception_handler",
}

REST_CUSTOM_SETTINGS = {
    "DEFAULT_QUERY_PARAMETER_PARSER_CLASS": (
        "utils.drf.parsers.CamelCaseJSONQueryParameterParser"
    ),
}

# drf-yasg settings
# https://drf-yasg.readthedocs.io/en/stable/settings.html
SWAGGER_SETTINGS = {
    "USE_SESSION_AUTH": False,
    "PERSIST_AUTH": True,
    "REFETCH_SCHEMA_WITH_AUTH": True,
    "REFETCH_SCHEMA_ON_LOGOUT": True,
    "SECURITY_DEFINITIONS": {
        "Bearer": {
            "type": "apiKey",
            "description": "JWT",
            "name": "Authorization",
            "in": "header",
        },
    },
}

# django-cors-header settings
# https://github.com/ottoyiu/django-cors-headers
# we need to allow access from everywhere (Web-Frontend, SMP Clients, etc)
CORS_ORIGIN_ALLOW_ALL = True
CORS_ALLOW_HEADERS = default_headers + ("content-disposition",)

# django-rest-framework-simplejwt settings
# https://github.com/jazzband/djangorestframework-simplejwt
_JWT_EXPIRATION_DELTA_IN_MINUTES = datetime.timedelta(
    minutes=int(
        os.environ.get(  # noqa
            "JWT_EXPIRATION_DELTA_IN_MINUTES", 60 * 24 if DEBUG else 60  # noqa
        )
    )
)
_JWT_REFRESH_EXPIRATION_DELTA_IN_DAYS = datetime.timedelta(
    minutes=int(
        os.environ.get(  # noqa
            "JWT_EXPIRATION_DELTA_IN_MINUTES", 60 * 24 if DEBUG else 120  # noqa
        )
    )
)
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": _JWT_EXPIRATION_DELTA_IN_MINUTES,
    "REFRESH_TOKEN_LIFETIME": _JWT_REFRESH_EXPIRATION_DELTA_IN_DAYS,
    "ROTATE_REFRESH_TOKENS": False,
    "BLACKLIST_AFTER_ROTATION": False,
    "UPDATE_LAST_LOGIN": False,
    "ALGORITHM": "HS256",
    "SIGNING_KEY": SECRET_KEY,  # noqa
    "VERIFYING_KEY": None,
    "AUDIENCE": None,
    "ISSUER": None,
    "JWK_URL": None,
    "LEEWAY": 0,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "AUTH_HEADER_NAME": "HTTP_AUTHORIZATION",
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": JwtClaims.USER_ID.value,
    "USER_AUTHENTICATION_RULE": (
        "rest_framework_simplejwt.authentication.default_user_authentication_rule"
    ),
    "AUTH_TOKEN_CLASSES": ("rest_framework_simplejwt.tokens.AccessToken",),
    "TOKEN_TYPE_CLAIM": "token_type",
    "TOKEN_USER_CLASS": "rest_framework_simplejwt.models.TokenUser",
    "JTI_CLAIM": "jti",
    "SLIDING_TOKEN_REFRESH_EXP_CLAIM": "refresh_exp",
    "SLIDING_TOKEN_LIFETIME": _JWT_EXPIRATION_DELTA_IN_MINUTES,
    "SLIDING_TOKEN_REFRESH_LIFETIME": _JWT_REFRESH_EXPIRATION_DELTA_IN_DAYS,
}

# dj-rest-auth
# https://dj-rest-auth.readthedocs.io/
REST_AUTH = {
    "JWT_AUTH_COOKIE": "__Secure-token",
}

# SecurityMiddleware
# https://docs.djangoproject.com/en/1.11/ref/middleware/#django.middleware.security.SecurityMiddleware
# TODO: drop NOSNIFF and XSS protection by the time we serve swagger separately
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_BROWSER_XSS_FILTER = True

# django-csp settings
# https://github.com/mozilla/django-csp
# `settings_base`.py defines more CSP_* settings
CSP_CONNECT_SRC += ("'self'",)  # noqa
CSP_IMG_SRC += (  # noqa
    "online.swagger.io",
    "data:",
)
CSP_STYLE_SRC += (  # noqa
    "fonts.googleapis.com",
    "'unsafe-inline'",
)
CSP_SCRIPT_SRC += ("'unsafe-inline'",)  # noqa
CSP_FONT_SRC += ("fonts.gstatic.com",)  # noqa

# Grafana Auth Settings
GRAFANA_AUTH_DASHBOARD_URL_PATH = "/d-solo/airgreen/airgreen"
GRAFANA_AUTH_USER = "guest"

# Argos Device Authentication Settings
MAX_AGE_ACCEPTED = 60 * 10
FALLBACK_TUS_HOST = f"tus.{DOMAIN}"  # noqa
DATETIME_INPUT_FORMATS = ["%Y-%m-%d %H:%M:%S.%f%z"]
