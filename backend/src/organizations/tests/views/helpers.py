# -*- coding: utf-8 -*-
from rest_framework.reverse import reverse

__all__ = [
    "build_organization_url",
    "get_nested_user_serialization",
    "get_organization_serialization",
]


def build_absolute_uri(response, uri):
    return response.wsgi_request.build_absolute_uri(uri)


def build_organization_url(response, organization):
    role = (
        "customer" if organization.role == organization.ROLE_CUSTOMER else "distributor"
    )
    return build_absolute_uri(
        response,
        reverse(f"v1:organizations:{role}-detail", kwargs={"pk": organization.id}),
    )


def get_nested_user_serialization(response, user):
    if user is None:
        return None

    return dict(
        (
            (
                "url",
                response.wsgi_request.build_absolute_uri(
                    reverse("v1:accounts:user-detail", kwargs={"pk": user.id})
                ),
            ),
            (
                "id",
                user.id,
            ),
            (
                "email",
                user.email,
            ),
            (
                "date_created",
                None
                if user.date_created is None
                else user.date_created.isoformat().replace("+00:00", "Z"),
            ),
            (
                "date_confirmed",
                None
                if user.date_confirmed is None
                else user.date_confirmed.isoformat().replace("+00:00", "Z"),
            ),
            (
                "date_last_invitation_email_sent",
                None
                if user.date_last_invitation_email_sent is None
                else user.date_last_invitation_email_sent.isoformat().replace(
                    "+00:00", "Z"
                ),
            ),
            ("is_active", user.is_active),
        )
    )


def get_organization_serialization(response, organization, excludes=None, **changes):
    excludes = excludes or set()
    data = dict(
        (
            (
                "id",
                changes.get("id", organization.id),
            ),
            (
                "url",
                changes.get("url", build_organization_url(response, organization)),
            ),
            (
                "master_data_id",
                changes.get("master_data_id", organization.master_data_id),
            ),
            (
                "role",
                changes.get("role", organization.role_name),
            ),
            (
                "name",
                changes.get("name", organization.name),
            ),
            (
                "unit",
                changes.get("unit", organization.unit),
            ),
            (
                "phone",
                changes.get("phone", organization.phone),
            ),
            (
                "timezone",
                changes.get("timezone", organization.timezone),
            ),
            (
                "homepage",
                changes.get("homepage", organization.homepage),
            ),
            (
                "logo",
                changes.get(
                    "logo",
                    dict(
                        (
                            ("url", None),
                            ("width", None),
                            ("height", None),
                        )
                    ),
                ),
            ),
            (
                "address",
                changes.get(
                    "address",
                    dict(
                        (
                            ("street", organization.address_street),
                            ("postal_code", organization.address_postal_code),
                            ("city", organization.address_city),
                            ("region", organization.address_region),
                            ("country_code", organization.address_country_code),
                        )
                    ),
                ),
            ),
            (
                "coordinates",
                changes.get(
                    "coordinates",
                    dict(
                        (
                            ("longitude", organization.coordinates.x),
                            ("latitude", organization.coordinates.y),
                        )
                    )
                    if organization.coordinates
                    else None,
                ),
            ),
            (
                "organization_admin_user",
                get_nested_user_serialization(
                    response, organization.organization_admin_user
                ),
            ),
            (
                "period_of_validity_end",
                None
                if organization.period_of_validity_end is None
                else organization.period_of_validity_end.isoformat().replace("+00:00", "Z"),
            ),
            (
                "period_of_validity_start",
                None
                if organization.period_of_validity_start is None
                else organization.period_of_validity_start.isoformat().replace("+00:00", "Z"),
            ),
            ("max_active_users", organization.max_active_users),
            ("n_instruments", organization.instruments.count()),
            ("max_quota", organization.max_quota),
            ("current_quota", organization.current_quota),
            ("is_being_deleted", organization.is_being_deleted),
            (
                "billing_currency",
                changes.get("billing_currency", organization.billing_currency),
            ),
        )
        + (
            (
                (
                    "parent_distributor",
                    changes.get(
                        "parent_distributor",
                        build_absolute_uri(response, organization.parent_distributor.url)
                        if organization.parent_distributor
                        else None,
                    ),
                ),
            )
            if organization.is_customer
            else ()
        )
    )

    include_n_users = not "n_users" in excludes
    users = list(organization.users.all()) if include_n_users else []

    if include_n_users:
        data["n_users"] = len(users)
    else:
        excludes.remove("n_users")

    for exclude in excludes:
        if exclude in data:
            del data[exclude]

    return data
