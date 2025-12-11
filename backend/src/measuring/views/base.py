# -*- coding: utf-8 -*-

from rest_framework import viewsets, status
from rest_framework.response import Response

from accounts.permissions import IsAuthenticatedUser, IsSuperUser
from measuring.tasks import download_measuring_site_static_map
from measuring.tasks import (delete_measuring_instrument)



class MeasuringViewSet(viewsets.ModelViewSet):
    """
    Base class for measuring API endpoints
    """

    permission_classes = (IsAuthenticatedUser,)

    def get_permissions(self):
        if self.action in ("update",):
            return [IsSuperUser()]
        return [permission_class() for permission_class in self.permission_classes]

    def get_queryset(self):
        queryset = super().get_queryset()

        if getattr(self, "swagger_fake_view", False):
            return queryset

        if not self.request.auth:
            return queryset

        if not self.request.user.is_superuser:
            queryset = queryset.filter(owner=self.request.user.organization)
            # For serialization of the owner url we need the owner `role` field.
            # If the calling user is the owner (which should always be the case for non super users)
            # the role can be obtained from the JwtToken. But for superusers we need to query it from
            # the measuring instance.
            # See `OrganizationHyperlinkedRelatedField.get_url()`
            # TODO: we might want to only query the role. But the `only` call might be rather complex.
            queryset = queryset.select_related("owner")
        return queryset

    def get_serializer(self, *args, **kwargs):
        serializer = super().get_serializer(*args, **kwargs)
        if (
            self.action
            in (
                "create",
                "update",
                "partial_update",
            )
            and self.request.user.is_superuser
        ):
            if "owner" in serializer.fields:
                serializer.fields["owner"].read_only = False
        return serializer

    def perform_create(self, serializer):
        kwargs = {}
        if "owner" in serializer.fields and serializer.fields["owner"].read_only:
            kwargs["owner"] = self.request.user.organization
        if "creator" in serializer.fields and serializer.fields["creator"].read_only:
            kwargs["creator"] = self.request.user
        instance = serializer.save(**kwargs)
        download_measuring_site_static_map.delay(instance.pk)

    def perform_delayed_destroy(
        self, celery_task, delete_in_progress_flag="is_being_deleted"
    ):
        instance = self.get_object()
        setattr(instance, delete_in_progress_flag, True)
        instance.save(update_fields=[delete_in_progress_flag])
        celery_task.delay(instance.pk, mail_to=self.request.user.email)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def perform_destroy(self, instance):
        instance.is_being_deleted = True
        instance.save()
        delete_measuring_instrument(instance.pk)
        return Response(status=status.HTTP_204_NO_CONTENT)
