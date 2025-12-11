# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

from urllib import parse

from django.contrib.auth import get_user_model
from django.core.exceptions import ObjectDoesNotExist
from django.urls import Resolver404, get_script_prefix, resolve
from django.utils.encoding import uri_to_iri
from django.utils.translation import gettext_lazy as _
from drf_queryfields import QueryFieldsMixin
from rest_framework import serializers
from rest_framework.fields import get_attribute
from rest_framework.relations import ObjectTypeError, ObjectValueError
from rest_framework.serializers import BaseSerializer

from measuring.serializer_fields import CurrencyCodeField
from organizations.models import Customer, Distributor, Organization
from utils.drf.serializers import CoordinatesField, WriteOnceMixin
from utils.geo import COUNTRY_CHOICES


class OrganizationHyperlinkedRelatedField(serializers.HyperlinkedRelatedField):
    """
    `HyperlinkedRelatedField` for `organizations.Organization` model instances
    """

    view_name = "organizations:{role}-detail"

    def __init__(self, **kwargs):
        default_qs = (
            None if kwargs.get("read_only", None) else Organization.objects.all()
        )
        self.queryset = kwargs.pop("queryset", default_qs)
        super().__init__(**kwargs)

    def use_pk_only_optimization(self):
        return True

    def get_attribute(self, instance):
        attribute = super().get_attribute(instance)
        if self.use_pk_only_optimization() and self.source_attrs:
            organization = get_attribute(instance, self.source_attrs)
            attribute.role_name = organization.role_name
        return attribute

    def get_url(self, obj, view_name, request, format):
        if hasattr(obj, "pk") and obj.pk in (None, ""):
            return None

        lookup_value = getattr(obj, self.lookup_field)
        kwargs = {self.lookup_url_kwarg: lookup_value}

        # optimization
        if hasattr(obj, "role_name"):
            role = obj.role_name
        elif obj.pk == request.user.organization.id:
            role = (
                "distributor"
                if request.user.organization.is_distributor
                else "customer"
            )
        else:
            role = Organization.objects.only("role").get(id=obj.pk).role_name
        return self.reverse(
            view_name.format(role=role), kwargs=kwargs, request=request, format=format
        )

    def get_object(self, view_name, view_args, view_kwargs):
        lookup_value = view_kwargs[self.lookup_url_kwarg]
        lookup_kwargs = {
            self.lookup_field: lookup_value,
            "role": (
                Organization.ROLE_DISTRIBUTOR
                if "distributor" in view_name
                else Organization.ROLE_CUSTOMER
            ),
        }
        queryset = self.get_queryset()
        if queryset is None:
            queryset = Organization.objects.all()

        return queryset.get(**lookup_kwargs)

    def to_internal_value(self, data):
        request = self.context.get("request")
        try:
            http_prefix = data.startswith(("http:", "https:"))
        except AttributeError:
            self.fail("incorrect_type", data_type=type(data).__name__)

        if http_prefix:
            # If needed convert absolute URLs to relative path
            data = parse.urlparse(data).path
            prefix = get_script_prefix()
            if data.startswith(prefix):
                data = "/" + data[len(prefix) :]

        data = uri_to_iri(parse.unquote(data))

        try:
            match = resolve(data)
        except Resolver404:
            self.fail("no_match")

        try:
            expected_viewname = request.versioning_scheme.get_versioned_viewname(
                self.view_name, request
            )
            if expected_viewname == "v1:organizations:{role}-detail":
                expected_viewname = match.view_name
        except AttributeError:
            expected_viewname = self.view_name

        if match.view_name != expected_viewname:
            self.fail("incorrect_match")

        try:
            return self.get_object(match.view_name, match.args, match.kwargs)
        except (ObjectDoesNotExist, ObjectValueError, ObjectTypeError):
            self.fail("does_not_exist")


class OrganizationHyperlinkedIdentityField(OrganizationHyperlinkedRelatedField):
    """
    `HyperlinkedIdentityField` for `organizations.Organization` model instances
    """

    def __init__(self, **kwargs):
        kwargs["read_only"] = True
        kwargs["source"] = "*"
        super().__init__(**kwargs)


class NestedOrganizationAddressSerializer(serializers.Serializer):
    """
    Serialize address parameters
    """

    street = serializers.CharField(source="address_street", allow_blank=True)
    postal_code = serializers.CharField(source="address_postal_code", allow_blank=True)
    city = serializers.CharField(source="address_city", allow_blank=True)
    region = serializers.CharField(
        source="address_region", allow_blank=True, required=False
    )
    country_code = serializers.ChoiceField(
        source="address_country_code", allow_blank=True, choices=COUNTRY_CHOICES
    )

    def create(self, validated_data):
        pass

    def update(self, instance, validated_data):
        pass


class NestedOrganizationLogoSerializer(serializers.Serializer):
    """
    Serialize image fields
    """

    url = serializers.ImageField(source="logo")
    width = serializers.IntegerField(source="logo_width")
    height = serializers.IntegerField(source="logo_height")

    def update(self, instance, validated_data):
        pass

    def create(self, validated_data):
        pass


class NestedUserSerializer(serializers.ModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name="accounts:user-detail")

    class Meta:
        model = get_user_model()
        fields = (
            "url",
            "id",
            "email",
            "date_created",
            "date_confirmed",
            "date_last_invitation_email_sent",
            "is_active",
        )


class OrganizationSerializer(
    WriteOnceMixin, QueryFieldsMixin, serializers.ModelSerializer
):
    """
    Abstract serializer class for Organization objects
    """

    url = OrganizationHyperlinkedIdentityField()
    coordinates = CoordinatesField(required=False)
    address = NestedOrganizationAddressSerializer(source="*", required=False)
    logo = NestedOrganizationLogoSerializer(source="*", read_only=True)
    logo_upload_file = serializers.ImageField(
        source="logo", required=False, write_only=True
    )
    n_users = serializers.IntegerField(read_only=True)
    organization_admin_user = NestedUserSerializer(read_only=True)
    role = serializers.CharField(source="role_name", read_only=True)
    n_instruments = serializers.IntegerField(read_only=True)
    billing_currency = CurrencyCodeField(required=False)
    period_of_validity_start = serializers.DateTimeField(
        required=False, allow_null=True
    )
    period_of_validity_end = serializers.DateTimeField(required=False, allow_null=True)
    confirm_period_validity_change = serializers.BooleanField(
        required=False, write_only=True
    )

    max_quota = serializers.IntegerField(min_value=0, required=False, allow_null=True)

    confirm_quota_charge = serializers.BooleanField(required=False, write_only=True)

    class Meta:
        model = Organization
        fields = (
            "id",
            "url",
            "master_data_id",
            "role",
            "name",
            "unit",
            "timezone",
            "homepage",
            "logo",
            "logo_upload_file",
            "address",
            "coordinates",
            "n_users",
            "organization_admin_user",
            "max_active_users",
            "n_instruments",
            "phone",
            "is_being_deleted",
            "max_quota",
            "current_quota",
            "period_of_validity_start",
            "period_of_validity_end",
            "confirm_period_validity_change",
            "billing_currency",
            "confirm_quota_charge",
        )
        read_only_fields = ("is_being_deleted",)

    def _validate_quota(self, attrs):
        if self.fields["max_quota"].read_only or "max_quota" not in attrs:
            return attrs

        request = self.context.get("request")
        is_not_su = (
            request and hasattr(request, "user") and not request.user.is_superuser
        )

        max_quota = 0 if not self.instance else self.instance.max_quota
        new_max_quota = attrs.get("max_quota", None) or 0
        attrs["max_quota"] = new_max_quota

        if is_not_su and new_max_quota < max_quota:
            raise serializers.ValidationError(
                {"max_quota": _("Max quota can not be decreased.")},
                code="invalid",
            )

        # Test that a non-superuser needs to confirm that he is being charged
        # when adding quota hours
        confirm_quota_charge = attrs.pop("confirm_quota_charge", False)
        if is_not_su and new_max_quota > max_quota:
            if not confirm_quota_charge:
                raise serializers.ValidationError(
                    {
                        "confirm_quota_charge": _(
                            "Please confirm that DataCollect TrafficSystems GmbH"
                            " charges for adding quota hours."
                        )
                    },
                    code="invalid",
                )
            attrs["add_quota_hours_confirmed"] = True

        return attrs

    def _validate_period_of_validity(self, attrs):
        if (
            self.fields["period_of_validity_start"].read_only
            or self.fields["period_of_validity_end"].read_only
        ):
            return attrs

        period_of_validity_start = attrs.get("period_of_validity_start", None)
        period_of_validity_end = attrs.get("period_of_validity_end", None)
        confirm_period_validity_change = attrs.pop(
            "confirm_period_validity_change", False
        )

        if (
            period_of_validity_start
            and period_of_validity_end
            and period_of_validity_start > period_of_validity_end
        ):
            raise serializers.ValidationError(
                {
                    "period_of_validity_start": _(
                        "Start date can not be greater than end date."
                    )
                },
                code="exceeds_end_date",
            )

        if not period_of_validity_end:
            errors = {
                "period_of_validity_end": BaseSerializer.default_error_messages[
                    "required"
                ],
            }
            if not period_of_validity_start:
                errors["period_of_validity_start"] = (
                    BaseSerializer.default_error_messages
                )["required"]

            raise serializers.ValidationError(errors, code="required")

        # Test that a non-superuser needs to confirm that he is being charged when
        # changing the period of validity
        has_period_of_validity_changed = period_of_validity_start != (
            None if not self.instance else self.instance.period_of_validity_start
        ) or period_of_validity_end != (
            None if not self.instance else self.instance.period_of_validity_end
        )

        request = self.context.get("request")
        is_not_su = (
            request and hasattr(request, "user") and not request.user.is_superuser
        )

        if (
            is_not_su
            and has_period_of_validity_changed
            and not confirm_period_validity_change
        ):
            raise serializers.ValidationError(
                {
                    "confirm_period_validity_change": _(
                        "Please confirm that DataCollect TrafficSystems GmbH charges"
                        " for changing the validity period."
                    )
                },
                code="invalid",
            )

        attrs["period_validity_change_confirmed"] = (
            is_not_su and has_period_of_validity_changed
        )
        return attrs

    def validate(self, attrs):
        attrs = self._validate_quota(attrs)
        attrs = self._validate_period_of_validity(attrs)
        return attrs

    def to_representation(self, instance):
        if "organization_admin_user" in self.fields:
            # Ensure the organization admin user is always returned as
            # a nested sub serializer.
            # This is necessary because the view
            # changes the field to editable HyperLinkRelatedField
            # for update (and partial update).
            self.fields["organization_admin_user"] = NestedUserSerializer(
                read_only=True
            )
        return super(OrganizationSerializer, self).to_representation(instance)


class ChangeOrganizationSerializerMixin(OrganizationSerializer):
    def _validate_period_of_validity(self, attrs):
        if (
            "period_of_validity_start" not in attrs
            and "period_of_validity_end" not in attrs
        ):
            return attrs
        return super()._validate_period_of_validity(attrs)


class CustomerSerializer(OrganizationSerializer):
    parent_distributor = OrganizationHyperlinkedRelatedField(
        queryset=Organization.objects.all(),
        required=False,
    )

    class Meta:
        model = Customer
        fields = OrganizationSerializer.Meta.fields + ("parent_distributor",)


class DistributorSerializer(OrganizationSerializer):
    # customers = CustomerSerializer(many=True, read_only=True)

    class Meta:
        model = Distributor
        fields = OrganizationSerializer.Meta.fields
