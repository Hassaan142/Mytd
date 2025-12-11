from django.contrib.auth import get_user_model
from django.utils.translation import gettext_lazy as _

from celery import shared_task

from accounts.tasks import delete_user
from organizations.models import Organization
from measuring.models import Measurement, MeasuringSite
from reporting.models import Report


@shared_task
def delete_organization(organization_id, email_organization_admin=True):
    organization = Organization.objects.get(pk=organization_id)
    organization_admin_user = organization.organization_admin_user
    # Delete all measurements and reports where the organization is an owner
    Report.objects.filter(owner=organization).delete()
    Measurement.objects.filter(owner=organization).delete()
    # It might be the case that we have measurements allocated to the measuring site
    # which are not owned by the organization which is the owner of the site. In general
    # this can only happen when the superuser has uploaded measurements to this site!
    # To solve this issue we are going re-allocate the owner of the site to one owner
    # that is found in the measurements of the site.
    for measurement in (
        Measurement.objects.filter(measuring_site__owner=organization)
        .order_by("measuring_site")
        .distinct("measuring_site")
    ):
        site = measurement.measuring_site
        site.owner = measurement.owner
        site.save(update_fields=["owner"])
    MeasuringSite.objects.filter(owner=organization).delete()
    # Now delete all users belonging to the organization
    for user in get_user_model().objects.filter(organization=organization):
        user.is_being_deleted = True
        user.save()
        delete_user.run(user.pk)
    # After that delete the organization itself
    organization.delete()
    if organization_admin_user and email_organization_admin:
        # TODO: user-friendly email message
        organization_admin_user.email_user(
            subject=_("Your organization was deleted."),
            message=_(f"Your organization {organization.name} was deleted."),
        )
    return True
