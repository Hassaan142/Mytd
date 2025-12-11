# -*- coding: utf-8 -*-
from __future__ import annotations

import base64
import datetime
import hashlib

from django.conf import settings
from django.core.cache import cache
from django.http import Http404
from rest_framework import status, viewsets, mixins
from rest_framework.fields import ImageField
from rest_framework.request import Request, clone_request
from rest_framework.response import Response


def upload_image_to_cache(request: Request, domain: str) -> Response:
    file_obj = request.data.get("file", None)
    f = ImageField().to_internal_value(file_obj)
    f_content = f.read()
    cache_key = base64.urlsafe_b64encode(
        hashlib.md5(b"".join([str(request.user.id).encode(), domain.encode()])).digest()
    ).decode()
    cache.set(
        cache_key,
        f_content,
        getattr(settings, "JWT_AUTH", {})
        .get("JWT_EXPIRATION_DELTA", datetime.timedelta(minutes=15))
        .total_seconds(),
    )

    return Response(
        {
            "key": cache_key,
        },
        status=status.HTTP_200_OK,
    )


class GenericViewSetExt(viewsets.GenericViewSet):
    serializer_classes = None
    permission_classes_map = None

    def get_serializer_class(self):
        serializer_class = super().get_serializer_class()
        if not self.request.auth or not self.serializer_classes:
            return serializer_class

        user_role = "superuser" if self.request.user.is_superuser else "user"
        return self.serializer_classes.get(
            f"{user_role}_{self.action}",
            self.serializer_classes.get(user_role, self.serializer_class),
        )

    def get_permissions(self):
        permissions = super().get_permissions()
        if not self.request.auth or not self.permission_classes_map:
            return permissions

        return [
            permission_class()
            for permission_class in self.permission_classes_map.get(
                self.action, self.permission_classes
            )
        ]


class ReadOnlyModelViewSetExt(
    mixins.RetrieveModelMixin, mixins.ListModelMixin, GenericViewSetExt
):
    """
    A viewset that provides default `list()` and `retrieve()` actions.
    """

    pass


class ModelViewSetExt(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    mixins.ListModelMixin,
    GenericViewSetExt,
):
    pass


class PutAsCreateMixin(object):
    """
    The following mixin class may be used in order to support
    PUT-as-create behavior for incoming requests.
    """

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object_or_none()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)

        if instance is None:
            self.perform_create(serializer)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        self.perform_update(serializer)
        return Response(serializer.data)

    def partial_update(self, request, *args, **kwargs):
        kwargs['partial'] = True
        return self.update(request, *args, **kwargs)

    def perform_create(self, serializer):
        if not hasattr(self, 'lookup_fields'):
            lookup_url_kwarg = self.lookup_url_kwarg or self.lookup_field
            lookup_value = self.kwargs[lookup_url_kwarg]
            extra_kwargs = {self.lookup_field: lookup_value}
        else:
            # set kwargs for additional fields
            extra_kwargs = {
                field: self.kwargs[field]
                for field in self.lookup_fields if self.kwargs[field]
            }
        serializer.save(**extra_kwargs)

    def perform_update(self, serializer):
        serializer.save()

    def get_object_or_none(self):
        try:
            return self.get_object()
        except Http404:
            if self.request.method == 'PUT':
                # For PUT-as-create operation, we need to ensure that we have
                # relevant permissions, as if this was a POST request. This
                # will either raise a PermissionDenied exception, or simply
                # return None.
                self.check_permissions(clone_request(self.request, 'POST'))
            else:
                # PATCH requests where the object does not exist should still
                # return a 404 response.
                raise