# -*- coding: utf-8 -*-
"""
Django settings for mytd2 project (API).
"""

from __future__ import annotations

from mytd2.settings_base import *


# Application definition

INSTALLED_APPS.insert(0, 'django.contrib.admin')
# INSTALLED_APPS.insert(0, 'suit')
INSTALLED_APPS += [
    'django.contrib.sessions',
    'django.contrib.messages',
]

MIDDLEWARE = [
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
] + MIDDLEWARE

TEMPLATES[0]['DIRS'] = [os.path.join(BASE_DIR, 'mytd2/admin/templates')]


# SecurityMiddleware
# https://docs.djangoproject.com/en/1.11/ref/middleware/#django.middleware.security.SecurityMiddleware
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_BROWSER_XSS_FILTER = True


# django-csp settings
# https://github.com/mozilla/django-csp
# `settings_base`.py defines more CSP_* settings
CSP_FONT_SRC += (STATIC_URL_PARSED.netloc or "'self'",)
CSP_SCRIPT_SRC += ('cdnjs.cloudflare.com', "'self'", "'unsafe-inline'",)
CSP_STYLE_SRC += ('cdnjs.cloudflare.com', "'unsafe-inline'",)
CSP_IMG_SRC += ('cdnjs.cloudflare.com', 'http://*.tile.openstreetmap.org',)
