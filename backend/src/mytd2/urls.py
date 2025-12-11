# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, re_path
from django.views.static import serve

urls_conf = None
if settings.SERVICE_ID == "admin":
    from mytd2.admin import urls as admin_urls_conf

    urls_conf = admin_urls_conf
elif settings.SERVICE_ID == "api":
    from mytd2.api import urls as api_urls_conf

    urls_conf = api_urls_conf

urlpatterns = getattr(urls_conf, "urlpatterns", [])
handler404 = getattr(urls_conf, "handler404", None)
handler500 = getattr(urls_conf, "handler500", None)
handler403 = getattr(urls_conf, "handler403", None)
handler400 = getattr(urls_conf, "handler400", None)

if settings.LOAD_ADMIN_APP:
    urlpatterns += (path("admin/", admin.site.urls),)

# Remove since we cannot restrict it to su (only works with classic django middleware
# classes).
# urlpatterns += (path("silk/", include("silk.urls", namespace="silk")),)

if settings.DEBUG:

    def serve_media(*args, **kwargs):
        response = serve(*args, **kwargs)
        # uncomment to reproduce production behaviour
        # response["content-security-policy"] = (
        #     "img-src 'self'; script-src "
        #     "'self'; style-src 'self'; object-src 'none'"
        # )
        return response

    urlpatterns += [
        re_path(
            r"^media/(?P<path>.*)$",
            serve_media,
            {
                "document_root": settings.MEDIA_ROOT,
            },
        ),
    ]

    # Serve static files through django application.
    # This is something that the django development server does by default when
    # `DEBUG` setting is true and `django.contrib.staticfiles` is in `INSTALLED_APPS`.
    # However, we additionally activate it here to also allow serving static files
    # through the django application from a webserver different from the development
    # server (ofc only when `DEBUG` is true).
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
