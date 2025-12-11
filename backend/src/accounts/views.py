# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from urllib import parse

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import Group
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.encoding import force_str as force_text
from django.utils.http import urlsafe_base64_decode
from django.utils.translation import gettext_lazy as _
from rest_framework import viewsets, status, exceptions
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.fields import empty
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework_simplejwt.views import TokenObtainPairView, TokenViewBase
from track_counting import __version__ as COUNTING_VERSION

from accounts.permissions import (
    IsSuperUser,
    IsAuthenticatedUser,
    AllowAny,
    IsOrganizationAdmin,
    IsDistributorUser,
)
from accounts.serializers import (
    UserSerializer,
    GroupSerializer,
    PasswordSerializer,
    EMailSerializer,
    ConfirmationSerializer,
    JSONWebTokenForUserSerializer,
    UserInvitationLinkSerializer,
    MyTokenObtainPairSerializer,
    SystemInfoResponseSerializer,
)
from accounts.tasks import delete_user
from accounts.utils import (
    account_confirm_token_generator,
    password_reset_token_generator,
)
from mytd2.api.settings import GRAFANA_AUTH_DASHBOARD_URL_PATH, GRAFANA_AUTH_USER
from organizations.models import Organization
from utils.drf.exceptions import Conflict


class JSONWebTokenForUser(TokenViewBase):
    """
    API View that allows superusers to obtain a token for a different user
    """

    permission_classes = [IsSuperUser]
    authentication_classes = api_settings.DEFAULT_AUTHENTICATION_CLASSES
    serializer_class = JSONWebTokenForUserSerializer


class MyTokenObtainPairView(TokenObtainPairView):
    serializer_class = MyTokenObtainPairSerializer


class UserViewSet(viewsets.ModelViewSet):
    """
    API endpoint that allows users to be viewed or edited.

    retrieve:
    Return the given user.

    list:
    Return a list of all the existing users.

    create:
    Create a new user instance.

    delete:
    Delete an existing user instance.

    partial_update:
    Change an existing user instance.

    get_invitation_link:
    Get invitation link for user.

    send_invitation:
    Send an activation mail to the user.

    send_password_reset:
    Send a password reset mail to the user.

    confirm:
    Confirm the user account.

    reset_password:
    Reset the user's password.

    set_password:
    Change the user's password.

    """

    permission_classes = [IsAuthenticatedUser]
    queryset = get_user_model().objects.all().order_by("-date_created")
    serializer_class = UserSerializer
    filterset_fields = ["organization"]

    def _parse_user_from_uidb64(self, uidb64):
        try:
            uid = force_text(urlsafe_base64_decode(uidb64))
        except (TypeError, ValueError, OverflowError):
            raise exceptions.ParseError()

        User = get_user_model()
        try:
            return User.objects.get(pk=uid)
        except User.DoesNotExist:
            raise exceptions.ParseError()

    def put(self, request, *args, **kwargs):
        return self.http_method_not_allowed(request, *args, **kwargs)

    def get_permissions(self):
        # customer users can only delete and change their account
        # distributors additionally can create and delete and send activation emails to their customer users
        # superuser are allowed to do anything
        if self.action in ("list",):
            self.permission_classes = [
                IsSuperUser | IsOrganizationAdmin | IsDistributorUser
            ]
        elif self.action in (
            "confirm",
            "reset_password",
            "send_password_reset",
        ):
            self.permission_classes = [AllowAny]
        elif self.action in (
            "create",
            "send_invitation",
            "get_invitation_link",
        ):
            self.permission_classes = [
                IsSuperUser | IsOrganizationAdmin | IsDistributorUser
            ]
        return [permission_class() for permission_class in self.permission_classes]

    def get_serializer_class(self):
        if self.action in ("get_invitation_link",):
            return UserInvitationLinkSerializer
        return super().get_serializer_class()

    def get_queryset(self):
        queryset = super().get_queryset()

        if getattr(self, "swagger_fake_view", False):
            return queryset

        q_filter = Q()
        if not self.request.user.is_superuser:
            q_filter |= Q(id=self.request.user.id)
            if self.request.user.is_organization_admin:
                q_filter |= Q(organization=self.request.user.organization)
            if self.request.user.organization.is_distributor:
                q_filter |= Q(
                    organization__parent_distributor=self.request.user.organization
                )
        return queryset.filter(q_filter)

    def get_serializer(self, *args, **kwargs):
        serializer = super().get_serializer(*args, **kwargs)
        instance_serializer = (
            serializer.child if hasattr(serializer, "child") else serializer
        )

        if self.request.auth:
            if self.kwargs.get("pk") == str(self.request.user.id):
                if not self.request.user.is_superuser:
                    instance_serializer.fields["email"].read_only = True
                # remove user fields only necessary for administration
                del instance_serializer.fields["date_created"]
                del instance_serializer.fields["date_last_invitation_email_sent"]
                del instance_serializer.fields["date_confirmed"]
                del instance_serializer.fields["links"].fields["get_invitation_link"]
                del instance_serializer.fields["links"].fields["send_invitation"]
                # users can not set their own activation status
                instance_serializer.fields["is_active"].read_only = True

            if not self.request.user.is_superuser:
                if self.action == "create":
                    organization_q_filter = Q()
                    if self.request.user.organization.is_distributor:
                        # ensure a distributor can only assign his own `organization.Customer` objects
                        organization_q_filter |= Q(
                            parent_distributor_id=self.request.user.organization.id
                        )
                    if self.request.user.is_organization_admin:
                        # ensure a organization admin can only assign his own `organization.Customer` objects
                        organization_q_filter |= Q(
                            organization_admin_user=self.request.user.id
                        )
                    serializer.fields[
                        "organization_id"
                    ].queryset = Organization.objects.filter(organization_q_filter)
                elif self.action == "partial_update":
                    # ensure non super users can not change their organization
                    del serializer.fields["organization_id"]

        return serializer

    @transaction.atomic
    def perform_create(self, serializer):
        user = serializer.save()
        user.set_unusable_password()
        user.save(update_fields=["password"])

    def perform_destroy(self, instance):
        # user has never confirmed registration so we can simply delete the instance
        # (TODO: maybe better use `last_login` because admins might have logged in with a user account and created data)
        if not instance.date_confirmed:
            instance.delete()
            return

        if instance.is_organization_admin and instance.organization.users.count() > 1:
            # User is organization admin and isn't last user in the organization
            raise Conflict(
                _("The organization admin user can not be deleted."),
                code="organization_admin_is_not_last_user",
            )

        instance.is_being_deleted = True
        instance.save()
        delete_user.delay(instance.pk)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["get"], url_path="get-invitation-link")
    def get_invitation_link(self, request, pk=None):
        user = self.get_object()
        if not user.is_active:
            raise Conflict(_("User is not activated."), code="not_activated")
        return Response(self.get_serializer(user).data)

    @action(detail=False, methods=["get"], url_path="auth_grafana_user")
    def auth_grafana_user(self, request):
        response = HttpResponse("")
        response["grafana_user"] = GRAFANA_AUTH_USER

        if "HTTP_X_ORIGINAL_URI" not in request.META:
            raise PermissionDenied()

        parsed_grafana_url = parse.urlsplit(request.META["HTTP_X_ORIGINAL_URI"])
        if parsed_grafana_url.path != GRAFANA_AUTH_DASHBOARD_URL_PATH:
            return response

        query_params = parse.parse_qs(parsed_grafana_url.query)
        var_serial = query_params.get("var-serial")
        if not var_serial:
            raise PermissionDenied()

        if not request.user.organization.instruments.filter(
            serial=var_serial[0]
        ).exists():
            raise PermissionDenied()

        return response

    # on client side consider https://robots.thoughtbot.com/is-your-site-leaking-password-reset-links and
    # https://code.djangoproject.com/ticket/27518
    @action(detail=True, methods=["put"], url_path="send-invitation")
    def send_invitation(self, request, pk=None):
        user = self.get_object()
        if not user.is_active:
            raise Conflict(_("User is not activated."), code="not_activated")
        user.send_invitation_email(issuer_mail=self.request.user.email)
        return Response(self.get_serializer(user).data)

    # on client side consider https://robots.thoughtbot.com/is-your-site-leaking-password-reset-links and
    # https://code.djangoproject.com/ticket/27518
    @action(detail=False, methods=["put"], url_path="send-password-reset")
    def send_password_reset(self, request):
        serializer = EMailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        User = get_user_model()
        try:
            user = User.objects.get(email=serializer.validated_data["email"])
        except User.DoesNotExist:
            # we are going to fail silently in order to prevent an attacker from
            # guessing registered email addresses
            pass
        else:
            issuer_mail = (
                self.request.user.email
                if self.request.user and self.request.user.is_superuser
                else None
            )
            user.send_password_reset_email(issuer_mail=issuer_mail)
        return Response({})

    @action(
        detail=False,
        methods=["post", "get"],
        url_name="confirm",
        url_path="confirm/(?P<uidb64>[0-9A-Za-z]+)/(?P<token>.+)",
    )
    def confirm(self, request, uidb64, token):
        user = self._parse_user_from_uidb64(uidb64)

        if not account_confirm_token_generator.check_token(user, token):
            raise exceptions.PermissionDenied()

        serializer = ConfirmationSerializer(instance=user, data=request.data or empty)
        if request.method == "GET":
            return Response(serializer.data)

        serializer.is_valid(raise_exception=True)
        serializer.save(
            date_confirmed=timezone.now(),
            password=make_password(serializer.validated_data["password"]),
        )
        user.send_registration_completed_email()
        return Response({})

    @action(
        detail=False,
        methods=["post"],
        url_name="reset-password",
        url_path="reset-password/(?P<uidb64>[0-9A-Za-z]+)/(?P<token>.+)",
    )
    def reset_password(self, request, uidb64, token):
        user = self._parse_user_from_uidb64(uidb64)

        if not password_reset_token_generator.check_token(user, token):
            raise exceptions.PermissionDenied()

        serializer = PasswordSerializer(data=request.data)
        if serializer.is_valid():
            user.set_password(serializer.validated_data["password"])
            user.save()
            return Response({})
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @action(
        detail=True, methods=["post"], url_name="set-password", url_path="set-password"
    )
    def set_password(self, request, pk):
        user = self.get_object()
        serializer = PasswordSerializer(data=request.data)
        if serializer.is_valid():
            user.set_password(serializer.validated_data["password"])
            user.save()
            return Response({})
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class SystemInfoViewSet(viewsets.GenericViewSet):
    serializer_class = SystemInfoResponseSerializer

    @action(methods=["GET"], detail=False)
    def get(self, request):
        git_branch, git_commit_hash = self.get_git_data()

        data = {
            "counting_version": COUNTING_VERSION,
            "git_branch": git_branch,
            "git_commit_hash": git_commit_hash,
        }

        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        return Response(serializer.data)

    @staticmethod
    def get_git_data():
        with open(settings.GIT_INFO_FILE_PATH, "r") as file:
            content = file.read().strip().split("\n")

        git_branch, git_commit_hash = (
            (content[0], content[1]) if len(content) > 1 else (None, None)
        )

        return git_branch, git_commit_hash


class GroupViewSet(viewsets.ModelViewSet):
    """
    API endpoint that allows groups to be viewed or edited.

    retrieve:
    Return the given group.

    list:
    Return a list of all the existing groups.

    create:
    Create a new group instance.

    delete:
    Delete an existing group instance.

    partial_update:
    Change an existing group instance.

    update:
    Update an existing group instance.
    """

    permission_classes = (IsSuperUser,)
    queryset = Group.objects.all()
    serializer_class = GroupSerializer
