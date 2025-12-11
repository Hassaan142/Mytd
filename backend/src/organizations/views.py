# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

from django.core.mail import send_mail
from django.db.models import Count
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.relations import HyperlinkedRelatedField
from rest_framework.response import Response

from accounts.conf import settings as accounts_settings
from accounts.models import User
from accounts.permissions import (
    IsAdministratedOrganization,
    IsAuthenticatedUser,
    IsDistributorUser,
    IsOrganizationAdmin,
    IsOrganizationObjectAdmin,
    IsSuperUser,
)
from organizations.models import Customer, Distributor, Organization
from organizations.serializers import (
    ChangeOrganizationSerializerMixin,
    CustomerSerializer,
    DistributorSerializer,
    OrganizationSerializer,
)
from organizations.tasks import delete_organization
from utils.drf.parsers import RandomFilenameImageFileUploadParser


class OrganizationViewSet(viewsets.ModelViewSet):
    """
    Base view set for Organization models
    """

    queryset = Organization.objects.all()
    serializer_class = OrganizationSerializer
    permission_classes = (IsSuperUser,)

    def get_permissions(self):
        if self.action in ("upload_logo", "remove_logo"):
            self.permission_classes = [
                IsSuperUser | IsOrganizationObjectAdmin | IsAdministratedOrganization
            ]
        elif self.action == "get_organizations":
            self.permission_classes = [IsSuperUser]
        return [permission_class() for permission_class in self.permission_classes]

    def get_queryset(self):
        queryset = (
            super()
            .get_queryset()
            .annotate(n_users=Count("users"), n_instruments=Count("instruments"))
        )

        if getattr(self, "swagger_fake_view", False):
            return queryset

        if not self.request.auth:
            return queryset

        queryset = queryset.select_related("organization_admin_user")
        return queryset

    def get_serializer(self, *args, **kwargs):
        serializer = super().get_serializer(*args, **kwargs)
        if not self.request.user.is_superuser and self.action in (
            "create",
            "update",
            "partial_update",
        ):
            if (
                not self.request.user.organization.is_distributor
                and "parent_distributor" in serializer.fields
            ):
                serializer.fields["parent_distributor"].read_only = True

            # Don't allow quota variables to be changed if not superuser or distributor
            if self.action in ("update", "partial_update") and (
                (self.request.user.organization.role == Customer.ROLE_CUSTOMER)
                or (
                    self.get_object().role == Distributor.ROLE_DISTRIBUTOR
                    and self.request.user.organization.role == Customer.ROLE_DISTRIBUTOR
                )
            ):
                serializer.fields["max_quota"].read_only = True
                serializer.fields["current_quota"].read_only = True
                serializer.fields["period_of_validity_start"].read_only = True
                serializer.fields["period_of_validity_end"].read_only = True

        if self.action in ("update", "partial_update"):
            user_qs = (
                User.objects.filter(organization=self.kwargs["pk"])
                if "pk" in self.kwargs
                else User.objects.none()
            )
            serializer.fields["organization_admin_user"] = HyperlinkedRelatedField(
                "accounts:user-detail", queryset=user_qs, required=user_qs.exists()
            )
        return serializer

    def perform_create(self, serializer):
        self._email_billable_changes(serializer)
        super().perform_create(serializer)

    def perform_update(self, serializer):
        self._email_billable_changes(serializer)
        super().perform_update(serializer)

    def _email_billable_changes(self, serializer):
        if serializer.validated_data.pop("add_quota_hours_confirmed", False):
            customer_name = (
                serializer.instance.name
                if serializer.instance
                else serializer.validated_data.get("name", "—")
            )
            quota_before = (
                serializer.instance.max_quota
                if serializer.instance and serializer.instance.max_quota
                else "—"
            )
            send_mail(
                "Add quota hours",
                f"{self.request.user} ({self.request.user.organization.name}) added"
                f" quota hours for customer: {customer_name}\nUser:"
                f" {self.request.user}\nOrganization:"
                f" {self.request.user.organization.name}\nMaster data ID:"
                f" {self.request.user.organization.master_data_id}\nQuota before:"
                f" {quota_before}\nNew"
                f" Quota: {serializer.validated_data.get('max_quota', None) or '—'}",
                None,
                [accounts_settings.ACCOUNTS_BILLING_EMAIL],
            )

        if serializer.validated_data.pop("period_validity_change_confirmed", False):
            customer_name = (
                serializer.instance.name
                if serializer.instance
                else serializer.validated_data.get("name", "—")
            )
            customer_master_data_id = (
                serializer.instance.master_data_id
                if serializer.instance
                else serializer.validated_data.get("master_data_id", "—")
            )
            start_date = (
                serializer.validated_data.get("period_of_validity_start", None) or "—"
            )
            end_date = (
                serializer.validated_data.get("period_of_validity_end", None) or "—"
            )
            send_mail(
                "Period of validity changed",
                f"{self.request.user} ({self.request.user.organization.name}) "
                f"changed the period of validity for organization {customer_name}:\n"
                f"User: {self.request.user}\n"
                f"Distributor: {self.request.user.organization.name}\n"
                "Distributor master data ID:"
                f" {self.request.user.organization.master_data_id}\n"
                f"Customer: {customer_name}\n"
                f"Customer master data ID: {customer_master_data_id}\n"
                "Start Date:"
                f" {start_date}\n"
                "End Date:"
                f" {end_date}",
                None,
                [accounts_settings.ACCOUNTS_BILLING_EMAIL],
            )

    def perform_destroy(self, instance):
        instance.is_being_deleted = True
        instance.save()
        delete_organization.delay(instance.pk)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(
        detail=True,
        methods=["put"],
        url_path="upload-logo",
        parser_classes=(RandomFilenameImageFileUploadParser,),
    )
    def upload_logo(self, request, pk=None, *args, **kwargs):
        organization = self.get_object()
        file_obj = request.data["file"]
        organization.logo.save(file_obj.name, file_obj, True)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(
        detail=True,
        methods=["delete"],
        url_path="remove-logo",
    )
    def remove_logo(self, request, pk=None, *args, **kwargs):
        organization = self.get_object()
        organization.logo.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CustomerViewSet(OrganizationViewSet):
    """
    API endpoint that allows customers to be viewed or edited.

    retrieve:
    Return the given customer.

    list:
    Return a list of all the existing customers.

    create:
    Create a new customer instance.

    delete:
    Delete an existing customer instance.

    partial_update:
    Change an existing customer instance.

    update:
    Update an existing customer instance.
    """

    permission_classes = (IsDistributorUser,)
    queryset = Customer.objects.all().order_by("id")
    serializer_class = CustomerSerializer
    filterset_fields = ["parent_distributor"]

    def get_permissions(self):
        if self.action in ("update",):
            self.permission_classes = [IsSuperUser & IsDistributorUser]
        elif self.action in ("retrieve", "list"):
            self.permission_classes = [IsAuthenticatedUser]
        elif self.action in (
            "partial_update",
            "destroy",
        ):
            self.permission_classes = [
                IsSuperUser | IsDistributorUser | IsOrganizationAdmin
            ]
        return super().get_permissions()

    def get_queryset(self):
        queryset = super().get_queryset()

        if getattr(self, "swagger_fake_view", False):
            return queryset

        queryset = queryset.select_related("parent_distributor")

        if not self.request.user.is_superuser:
            if not self.request.user.organization.is_distributor:
                # Users / organization admins are only allowed to retrieve / edit and
                # delete their own organization information
                queryset = queryset.filter(users=self.request.user)
            else:
                # distributors are only allowed to access their own customers
                queryset = queryset.filter(parent_distributor__users=self.request.user)

        return queryset

    def get_serializer_class(self):
        if self.action in ("update", "partial_update"):

            class Meta(CustomerSerializer.Meta):
                ref_name = f"ChangeCustomerSerializer_{self.action}"

            return type(
                "ChangeCustomerSerializer",
                (CustomerSerializer, ChangeOrganizationSerializerMixin),
                {"Meta": Meta},
            )
        return super().get_serializer_class()

    def get_serializer(self, *args, **kwargs):
        serializer = super().get_serializer(*args, **kwargs)
        # check for `request.data` in case of schema determination
        if not self.request.data:
            return serializer
        if self.action in ("update", "partial_update"):
            if not self.request.user.is_superuser:
                if serializer.instance and (
                    self.request.user.organization.id
                    != serializer.instance.parent_distributor_id
                    and self.request.user.id
                    != serializer.instance.organization_admin_user_id
                ):
                    raise PermissionDenied()

        elif self.action == "create":

            if "parent_distributor" not in serializer.initial_data:
                # Only do this when creating or the distributor will get
                # changed on random updates

                # Crucial that this is done before serializer validation
                # (and not later on, e.g., during `perform_create`)
                # in order to preserve the unique validation on `parent_distributor`
                # and `master_data_id` fields.
                serializer.initial_data["parent_distributor"] = (
                    self.request.user.organization.url
                )
            else:
                if not self.request.user.is_superuser and not serializer.initial_data[
                    "parent_distributor"
                ].endswith(self.request.user.organization.url):
                    raise PermissionDenied()

        return serializer


class DistributorViewSet(OrganizationViewSet):
    """
    API endpoint that allows distributors to be viewed or edited.

    retrieve:
    Return the given distributor.

    list:
    Return a list of all the existing distributors.

    create:
    Create a new distributor instance.

    delete:
    Delete an existing distributor instance.

    partial_update:
    Change an existing distributor instance.

    update:
    Update an existing distributor instance.
    """

    permission_classes = (IsSuperUser,)
    queryset = Distributor.objects.all().order_by("id")
    serializer_class = DistributorSerializer

    def get_permissions(self):
        if self.action in ("retrieve", "list"):
            self.permission_classes = [IsDistributorUser]
        elif self.action in (
            "partial_update",
            "destroy",
        ):
            self.permission_classes = [
                IsSuperUser | IsDistributorUser & IsOrganizationAdmin
            ]
        return super().get_permissions()

    def get_queryset(self):
        queryset = super().get_queryset()

        if getattr(self, "swagger_fake_view", False):
            return queryset

        # users / organization admins are only allowed to retrieve / edit and delete
        # their own organization information
        if not self.request.user.is_superuser:
            queryset = queryset.filter(users=self.request.user)

        return queryset

    def get_serializer_class(self):
        if self.action in ("update", "partial_update"):

            class Meta(DistributorSerializer.Meta):
                ref_name = f"ChangeDistributorSerializer_{self.action}"

            return type(
                "ChangeDistributorSerializer",
                (DistributorSerializer, ChangeOrganizationSerializerMixin),
                {"Meta": Meta},
            )
        return super().get_serializer_class()
