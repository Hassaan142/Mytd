# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from django.conf import settings
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.models import Group
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from accounts.token_claims import JwtClaims
from organizations.models import Organization
from organizations.serializers import OrganizationSerializer
from organizations.settings import ORGANIZATION_MAX_NUMBER_OF_ACCOUNTS

from rest_framework import exceptions

from organizations.utils import is_default_distributor


class UserHyperlinkedRelatedField(serializers.HyperlinkedRelatedField):
    """
    `HyperlinkedRelatedField` for `accounts.User` model instances
    """

    view_name = "accounts:user-detail"

    def __init__(self, **kwargs):
        default_qs = (
            None if kwargs.get("read_only", None) else get_user_model().objects.all()
        )
        self.queryset = kwargs.pop("queryset", default_qs)
        super().__init__(**kwargs)


class CurrentOwnerDefault:
    owner: Organization
    requires_context = True

    def __call__(self, serializer_field):
        return (
            serializer_field.context["request"].user.organization
            if "request" in serializer_field.context
            else None
        )

    def __repr__(self):
        return "{}()".format(self.__class__.__name__)


class MyTokenObtainPairSerializer(TokenObtainPairSerializer):
    _INCLUDE_DJANGO_PERMISSIONS = (
        "can_provision_argos_instrument",
        "can_create_airgreen_measurement",
    )

    default_error_messages = {
        **TokenObtainPairSerializer.default_error_messages,
        "dc_managed_organization_deactivated": _(
            "Your account has been deactivated. Please contact your distributor."
        ),
        "distributor_managed_organization_deactivated": _(
            "Your account has been deactivated. Please contact DataCollect."
        ),
    }

    def validate(self, attrs):
        ret = super().validate(attrs)
        if not self.user:
            return ret

        if not self.user.organization.is_valid:
            parent_distributor = self.user.organization.parent_distributor
            error_code = (
                "dc_managed_organization_deactivated"
                if not parent_distributor or is_default_distributor(parent_distributor)
                else "distributor_managed_organization_deactivated"
            )
            raise exceptions.AuthenticationFailed(
                self.error_messages[error_code],
                error_code,
            )

        return ret

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token[JwtClaims.EMAIL.value] = user.email
        token[JwtClaims.ORGANIZATION_ID.value] = user.organization_id
        token[JwtClaims.IS_SUPERUSER.value] = user.is_superuser
        token[JwtClaims.ROLE.value] = user.organization.role
        if user.organization.organization_admin_user:
            token[
                JwtClaims.ORGANIZATION_ADMIN_USER_ID.value
            ] = user.organization.organization_admin_user.id
        token[JwtClaims.PERMISSIONS.value] = list(
            user.user_permissions.filter(
                codename__in=cls._INCLUDE_DJANGO_PERMISSIONS
            ).values_list("codename", flat=True)
        )
        token[JwtClaims.TIMEZONE.value] = user.organization.timezone or "UTC"

        return token


class JSONWebTokenForUserSerializer(serializers.HyperlinkedModelSerializer):
    """
    Obtain token on behalf of another user.
    """

    user = UserHyperlinkedRelatedField()

    class Meta:
        model = get_user_model()
        fields = ("user",)

    def validate(self, attrs):
        user = attrs.get("user")
        if not user:
            return False

        validated_data = {}
        refresh = MyTokenObtainPairSerializer.get_token(user)
        validated_data["refresh"] = str(refresh)
        validated_data["access"] = str(refresh.access_token)
        return validated_data


class PasswordSerializer(serializers.ModelSerializer):
    class Meta:
        model = get_user_model()
        fields = ("password",)
        extra_kwargs = {"password": {"write_only": True}}

    def validate_password(self, value):
        password_validation.validate_password(value, self.instance)
        return value


class EMailSerializer(serializers.Serializer):
    email = serializers.EmailField(write_only=True)


class ConfirmationSerializer(PasswordSerializer):
    class Meta:
        model = get_user_model()
        fields = (
            "email",
            "first_name",
            "last_name",
            "honorific_prefix",
            "honorific_suffix",
            "password",
        )
        extra_kwargs = {"password": {"write_only": True}}


class UserLinksSerializer(serializers.ModelSerializer):
    get_invitation_link = serializers.HyperlinkedIdentityField(
        view_name="accounts:user-get-invitation-link", read_only=True
    )
    send_invitation = serializers.HyperlinkedIdentityField(
        view_name="accounts:user-send-invitation", read_only=True
    )

    class Meta:
        model = get_user_model()
        fields = (
            "get_invitation_link",
            "send_invitation",
        )


class UserSerializer(serializers.ModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name="accounts:user-detail")
    organization = OrganizationSerializer(required=False, read_only=True)
    organization_id = serializers.PrimaryKeyRelatedField(
        queryset=Organization.objects.all(),
        source="organization",
        write_only=True,
    )
    links = UserLinksSerializer(source="*", read_only=True)

    class Meta:
        model = get_user_model()
        fields = (
            "url",
            "id",
            "email",
            "first_name",
            "last_name",
            "honorific_prefix",
            "honorific_suffix",
            "organization",
            "organization_id",
            "date_created",
            "date_last_invitation_email_sent",
            "date_confirmed",
            "is_active",
            "links",
        )
        # setting field read_only here and resetting it in the view will cause
        # the field to be not required and having no unique constraint applied anymore
        # read_only_fields = ('email', 'organization', )
        read_only_fields = (
            "organization",
            "date_created",
            "date_last_invitation_email_sent",
            "date_confirmed",
        )

    def _is_activating(self, data):
        if self.instance and self.instance.is_active:
            return False

        return data.get("is_active", False)

    def validate(self, data):
        organization = (
            self.instance.organization
            if self.instance
            else data.get("organization", None)
        )
        if organization:
            if organization.users.count() >= ORGANIZATION_MAX_NUMBER_OF_ACCOUNTS:
                raise serializers.ValidationError(
                    _("Max. number of accounts reached."), code="users_quota"
                )
            if (
                self._is_activating(data)
                and organization.users.filter(is_active=True).count()
                >= organization.max_active_users
            ):
                raise serializers.ValidationError(
                    _("Max. number of active accounts reached."),
                    code="active_users_quota",
                )
        return data

    def create(self, validated_data):
        return self.Meta.model.objects.create_user(**validated_data)


class UserInvitationLinkSerializer(serializers.ModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name="accounts:user-detail")
    invitation_link = serializers.CharField(source="get_invitation_link")

    class Meta:
        model = get_user_model()
        fields = (
            "url",
            "id",
            "email",
            "invitation_link",
        )


class GroupSerializer(serializers.ModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name="accounts:group-detail")

    class Meta:
        model = Group
        fields = (
            "url",
            "name",
        )


# noinspection PyAbstractClass
class SystemInfoResponseSerializer(serializers.Serializer):
    counting_version = serializers.CharField(max_length=255)
    git_branch = serializers.CharField(max_length=255)
    git_commit_hash = serializers.CharField(max_length=7)


""" TUS Hook Calls """


# noinspection PyAbstractClass
class TusHookBodyHTTPRequestHeaderSerializer(serializers.Serializer):
    default_list_kwargs = {
        "max_length": 1,
        "min_length": 1,
        "required": True,
        "allow_null": False,
    }
    default_char_field_kwargs = {"allow_blank": False, "allow_null": False}

    authorization = serializers.ListField(
        child=serializers.CharField(**default_char_field_kwargs),
        **default_list_kwargs,
    )
    date = serializers.ListField(
        child=serializers.DateTimeField(allow_null=False, required=True),
        **default_list_kwargs,
    )
    device_serial = serializers.ListField(
        child=serializers.CharField(**default_char_field_kwargs),
        **default_list_kwargs,
    )
    tus_resumable = serializers.ListField(
        child=serializers.CharField(**default_char_field_kwargs),
        **default_list_kwargs,
    )
    x_forwarded_host = serializers.ListField(
        child=serializers.CharField(**default_char_field_kwargs),
        default=[getattr(settings, "FALLBACK_TUS_HOST", None)],
        **{**default_list_kwargs, "required": False},
    )
    host = serializers.ListField(
        child=serializers.CharField(**default_char_field_kwargs),
        default=[getattr(settings, "FALLBACK_TUS_HOST", None)],
        **{**default_list_kwargs, "required": False},
    )

    # TODO: Add validation here once "host" header starts being passed by tusd server
    #   https://github.com/tus/tusd/issues/935 (actually is solved)
    #   - Either one of x_forwarded_host or host should be present
    #   - The defaults above should also be removed for hosts

    def to_internal_value(self, data):
        internal_value = super().to_internal_value(data)
        # The data points that we are validating against will always have only one value by design
        # Actually, most http headers usually have only one value by design. Worth investigating
        data = {
            key: value[0] if isinstance(value, list) else value
            for key, value in internal_value.items()
        }
        return data


# noinspection PyAbstractClass
class TusHookBodyHTTPRequestSerializer(serializers.Serializer):
    # Must be put or post
    method = serializers.CharField(allow_null=False, allow_blank=False)
    uri = serializers.CharField(allow_null=False, allow_blank=False)
    header = TusHookBodyHTTPRequestHeaderSerializer(allow_null=False, required=True)


# noinspection PyAbstractClass
class TusHookBodyUploadSerializer(serializers.Serializer):
    id = serializers.CharField(allow_null=True, allow_blank=True, required=True)
    size = serializers.IntegerField(allow_null=True, required=True)
    size_is_deferred = serializers.BooleanField(default=False)
    offset = serializers.IntegerField(allow_null=True, required=True)
    meta_data = serializers.DictField(allow_empty=True, allow_null=True, required=True)
    is_partial = serializers.BooleanField(default=False)
    is_final = serializers.BooleanField(default=False)
    partial_uploads = serializers.ListField(
        child=serializers.CharField(allow_blank=True, allow_null=True),
        allow_null=True,
        required=True,
    )
    storage = serializers.DictField(allow_null=True, allow_empty=True, required=True)


# noinspection PyAbstractClass
class TusHookRequestSerializer(serializers.Serializer):
    upload = TusHookBodyUploadSerializer(allow_null=False, required=True)
    http_request = TusHookBodyHTTPRequestSerializer(allow_null=False, required=True)

    def get_argos_device_authentication_data(self, raise_exception=False):
        """
        We Could pass drill the functions to the fieldserializers so that the appropriate serializer
        sends its data and in the end the data can be merged.

        To do that, we will have to customize to_internal_value function of each serializer to return its  validated
        serializer object instead of the validated data in OrderedDict form. Seems Excessive, so, going with this
        solution for now.
        """
        self.is_valid(raise_exception=raise_exception)
        validated_data = self.validated_data
        return {
            "method": validated_data.get("http_request", {}).get("method"),
            "uri": validated_data.get("http_request", {}).get("uri"),
            "date": self.initial_data.get("http_request", {})
            .get("header", {})
            .get("date", [None])[0],
            "device_serial": validated_data.get("http_request", {})
            .get("header", {})
            .get("device_serial"),
            "host": validated_data.get("http_request", {})
            .get("header", {})
            .get("host"),
            "authorization": validated_data.get("http_request", {})
            .get("header", {})
            .get("authorization"),
        }


""" ARGOS Device Authentication """


# noinspection PyAbstractClass
class ArgosDeviceAuthenticationDataSerializer(serializers.Serializer):
    method = serializers.CharField(allow_null=False, allow_blank=False)
    uri = serializers.CharField(allow_null=False, allow_blank=False)
    date = serializers.DateTimeField(allow_null=False, required=True)
    host = serializers.CharField(allow_null=False, required=True)
    device_serial = serializers.CharField(allow_null=False, allow_blank=False)
    authorization = serializers.CharField(allow_null=False, allow_blank=False)
