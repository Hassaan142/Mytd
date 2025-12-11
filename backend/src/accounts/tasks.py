from django.contrib.auth import get_user_model
from django.utils.translation import gettext_lazy as _

from celery import shared_task


@shared_task
def delete_user(user_id, email_user=True):
    user = get_user_model().objects.get(pk=user_id)
    user.delete()
    if email_user:
        # TODO: user-friendly email message
        user.email_user(
            subject=_('Your account was deleted.'),
            message=_(f'Your account {user.email} was deleted.')
        )
    return True
