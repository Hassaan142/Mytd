# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from collections.abc import Mapping, Iterable

from csp.middleware import CSPMiddleware
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


class CSPMiddleware(CSPMiddleware):
    """
    A middleware implementing the Content-Security-Policy header.

    Subclasses csp.middleware.CSPMiddleware from the django-csp package
    * Only returns the header for content of type text/html.
    * Disables generating NONCE on each request if CSP_DISABLE_NONCE is set to True
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.disable_nonce = getattr(settings, 'CSP_DISABLE_NONCE', False)
        self.html_only = getattr(settings, 'CSP_FOR_HTML_ONLY', False)

    def process_request(self, request):
        if self.disable_nonce:
            return
        super().process_request(request)

    def process_response(self, request, response):
        if self.html_only and (not 'Content-Type' in response or \
                               not 'text/html' in response['Content-Type']):
            return response
        return super().process_response(request, response)


class XRobotsTagMiddleware(object):
    """
    A middleware implementing the X-Robots-Tag header.

    The value of the header will be read from the X_ROBOTS_TAG
    setting, which must be present and must be a dictionary where each value
    is a list containing a value included in the attribute VALID_X_ROBOTS_TAGS
    on this class (+ unavailable_after: [RFC-850 date/time])
    The dictionary key can be used to constrain the tags to a specific crawler.
    The `default` key applies the listed tags to all crawlers, e.g:
    X_ROBOTS_TAG = {
        'default': ['noindex', 'nofollow'],
        'googlebot': ['noarchive', 'unavailable_after: 25 Jun 2010 15:00:00 PST'],
    }

    """
    VALID_X_ROBOTS_TAGS = [
        'all',
        'noindex',
        'nofollow',
        'none',
        'noarchive',
        'nosnippet',
        'noodp',
        'notranslate',
        'noimageindex',
    ]

    def __init__(self, get_response):
        self.get_response = get_response
        if not hasattr(settings, 'X_ROBOTS_TAG') or \
                not isinstance(settings.X_ROBOTS_TAG, Mapping):
            raise ImproperlyConfigured(
                "settings.X_ROBOTS_TAG is not set or is not a mapping."
            )

        for key, values in settings.X_ROBOTS_TAG.items():
            if not isinstance(values, Iterable) or \
                    not all([v in self.VALID_X_ROBOTS_TAGS for v in values]) and \
                    not all([v.startswith('unavailable_after:') for v in values]):
                raise ImproperlyConfigured(
                    "settings.X_ROBOTS_TAG {} has an illegal value.".format(key)
                )

        self.x_robots_tag = ', '.join([
            '{}: {}'.format(key , ''.join(values)) if key != 'default' else ''.join(values) \
            for key, values in settings.X_ROBOTS_TAG.items()])


    def __call__(self, request):
        response = self.get_response(request)
        response['X-Robots-Tag'] = self.x_robots_tag
        return response
