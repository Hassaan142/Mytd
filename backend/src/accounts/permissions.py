# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from rest_framework.permissions import BasePermission, SAFE_METHODS

from accounts.token_claims import JwtClaims


class AllowAny(BasePermission):
    """
    Allow any access.
    This isn't strictly required, since you could use an empty
    permission_classes list, but it's useful because it makes the intention
    more explicit.
    """

    def has_permission(self, request, view):
        return True


class IsAuthenticated(BasePermission):
    """
    Allows access only to authenticated clients.
    """

    def has_permission(self, request, view):
        return request.auth is not None


class IsAuthenticatedUser(BasePermission):
    """
    Allows access only to authenticated users.
    """

    def has_permission(self, request, view):
        return (
            request.auth
            and hasattr(request.user, "is_anonymous")
            and not request.user.is_anonymous
        )


class IsAuthenticatedAndProvisionedDevice(BasePermission):
    """
    Allows access only to devices that are in the system and are provisioned.
    """

    def has_permission(self, request, view):
        return request.auth and request.user.is_provision_completed


class IsObjectCreator(IsAuthenticatedUser):
    def has_object_permission(self, request, view, obj):
        return obj.creator.id == request.user.id


class IsSuperUser(BasePermission):
    """
    Allows access only to super users.
    """

    def has_permission(self, request, view):
        return request.auth and request.user.is_superuser

    def has_object_permission(self, request, view, obj):
        return request.user.is_superuser


class IsAuthenticatedOrReadOnly(BasePermission):
    """
    The request is authenticated as a user, or is a read-only request.
    """

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or request.auth is not None


class PostSuperUserOnly(BasePermission):
    """
    Allow HTTP POST only to super users
    """

    def has_permission(self, request, view):
        return request.method != "POST" or request.auth and request.user.is_superuser


class CreateSuperUserOnly(BasePermission):
    """
    Allow creation only to super users
    """

    def has_permission(self, request, view):
        return view.action != "create" or request.auth and request.user.is_superuser


class IsDistributorUser(BasePermission):
    """
    Allows access only to distributor users.
    """

    def has_permission(self, request, view):
        return request.auth and request.user.organization.is_distributor


class IsAdministratedOrganization(BasePermission):
    def has_object_permission(self, request, view, obj):
        organization_id = obj.pk
        for (
            administrated_organization
        ) in request.user.administrated_organizations.all():
            if administrated_organization.id == organization_id:
                return True
        return False


class IsOrganizationAdmin(BasePermission):
    """
    Allows access only to organization admins.
    """

    def has_permission(self, request, view):
        return request.auth and request.user.is_organization_admin


class IsOrganizationObjectAdmin(BasePermission):
    def has_object_permission(self, request, view, obj):
        return obj.organization_admin_user == request.user


class HasPermissions(BasePermission):
    """
    Allows access only to clients with provided permissions.
    """

    def __init__(self, permissions):
        self.permissions = set(permissions)

    def __call__(self):
        return self

    def has_permission(self, request, view):
        return request.auth and self.permissions <= set(
            request.auth.get(JwtClaims.PERMISSIONS.value, [])
        )
