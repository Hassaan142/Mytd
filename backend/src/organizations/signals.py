from django.contrib.auth import get_user_model
from django.db.models.signals import post_delete, pre_delete
from django.dispatch import receiver

from organizations.tasks import delete_organization


@receiver(post_delete, sender=get_user_model())
def delete_organization_when_deleting_last_user(sender, instance, **kwargs):
    organization = instance.organization
    if organization.is_being_deleted or organization.users.count():
        return
    organization.is_being_deleted = True
    organization.save()
    delete_organization.delay(organization.id)