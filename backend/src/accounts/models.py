# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import posixpath

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser
from django.contrib.auth.models import PermissionsMixin
from django.core.exceptions import ObjectDoesNotExist
from django.core.mail import EmailMultiAlternatives
from django.db import models, transaction
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from django.utils.translation import gettext_lazy as _

from accounts.conf import settings as accounts_settings
from accounts.managers import UserManager
from accounts.utils import account_confirm_token_generator
from configurations.models import Configuration


class CIEmailField(models.EmailField):
    """
    Taken from: django.contrib.postgres.fields.citext.CIEmailField
    Soon will be deprecated by Django but is supported by postgresql nonetheless.
    https://docs.djangoproject.com/en/5.0/ref/contrib/postgres/fields/#citext-fields
    """

    def get_internal_type(self):
        return "CI" + super().get_internal_type()

    def db_type(self, connection):
        return "citext"


class User(AbstractBaseUser, PermissionsMixin):
    """
    Class implementing a custom fully featured User model with admin-compliant
    permissions.

    The class does not have a username field. Uses email as the
    USERNAME_FIELD for authentication.

    email and password are required. Other fields are optional.
    """

    email = CIEmailField(_("Email address"), unique=True)  # postgres specific!

    # technical fields
    date_created = models.DateTimeField(_("Date created"), default=timezone.now)
    date_confirmed = models.DateTimeField(_("Date of confirm"), null=True, blank=True)
    date_last_invitation_email_sent = models.DateTimeField(
        _("Date of last sent activation eMail"), null=True, blank=True
    )
    is_active = models.BooleanField(
        _("active"),
        default=False,
        help_text=_(
            "Designates whether this user should be treated as active. "
            "Unselect this instead of deleting accounts."
        ),
    )
    is_staff = models.BooleanField(
        _("staff status"),
        default=True,
        help_text=_("Designates whether the user can log into this admin site."),
    )

    # personal fields
    first_name = models.CharField(_("First name"), max_length=50)
    last_name = models.CharField(_("Last name"), max_length=150)

    honorific_prefix = models.CharField(
        _("Honorific prefix"), max_length=20, blank=True
    )
    honorific_suffix = models.CharField(
        _("Honorific suffix"), max_length=20, blank=True
    )

    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.PROTECT, related_name="users"
    )
    # Flag to mark the user as being in the deletion process
    is_being_deleted = models.BooleanField(_("Is being delete?"), default=False)

    objects = UserManager()

    EMAIL_FIELD = "email"
    USERNAME_FIELD = "email"
    # A list of the field names that will be prompted for when creating a user
    # via the createsuperuser management command. REQUIRED_FIELDS has
    # no effect in other parts of Django, like creating a user in the admin.
    # https://docs.djangoproject.com/en/1.11/topics/auth/customizing/#django.contrib.auth.models.CustomUser.REQUIRED_FIELDS
    REQUIRED_FIELDS = ["is_active"]

    class Meta:
        verbose_name = _("User")
        verbose_name_plural = _("Users")
        get_latest_by = "date_created"
        ordering = ["-date_created"]

    @property
    def is_organization_admin(self):
        if (
            self.organization
            and self.organization.organization_admin_user.id == self.id
        ):
            return True
        return False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._old_password = self.password

    def set_unusable_password(self):
        if settings.DEBUG:
            self.set_password(
                accounts_settings.ACCOUNTS_DEFAULT_UNUSABLE_PASSWORD_IF_DEBUG
            )
        return super().set_unusable_password()

    def clean(self):
        super().clean()
        self.email = self.__class__.objects.normalize_email(self.email)

    def get_full_name(self):
        """
        Returns the first_name plus the last_name, with a space in between.
        """
        full_name = "%s %s" % (self.first_name, self.last_name)
        return full_name.strip()

    def get_short_name(self):
        "Returns the short name for the user."
        return self.first_name

    def email_user(
        self, subject, message, from_email=None, html_message=None, **kwargs
    ):
        """
        Sends an email to this User.
        """
        mail = EmailMultiAlternatives(
            subject, message, from_email, [self.email], **kwargs
        )
        if html_message:
            mail.attach_alternative(html_message, "text/html")
        return bool(mail.send())

    def send_invitation_email(self, issuer_mail):
        """
        Sends an invitation email to this User.
        """
        context = {
            "invitation_link": self.get_invitation_link(),
            "site_name": "myTrafficData2.com",
        }
        text_content = render_to_string("accounts/invitation.txt", context)
        html_content = render_to_string("accounts/invitation.html", context)

        if self.email_user(
            _("Invitation for") + " MyTrafficData 2",
            text_content,
            bcc=[issuer_mail],
            html_message=html_content,
        ):
            self.date_last_invitation_email_sent = timezone.now()
            self.save(update_fields=["date_last_invitation_email_sent"])

    def get_invitation_link(self):
        uid = urlsafe_base64_encode(force_bytes(self.pk))
        token = account_confirm_token_generator.make_token(self)
        return posixpath.join(
            settings.URL_CLIENT_APPLICATION,
            accounts_settings.ACCOUNTS_CONFIRM_URL.strip("/"),
            uid,
            token,
            "",
        )

    def send_registration_completed_email(self):
        """
        Sends a 'registration completed' email to this User.
        """
        if not self.is_active:
            return False

        context = {
            "site_name": "myTrafficData2.com",
        }

        text_content = render_to_string("accounts/registration_completed.txt", context)
        html_content = render_to_string("accounts/registration_completed.html", context)

        return self.email_user(
            _("Registration completed"), text_content, html_message=html_content
        )

    def send_password_reset_email(self, issuer_mail=None):
        """
        Sends an email including an password reset link to this User.
        """
        context = {
            "username": self.get_username(),
            "password_reset_link": self.get_password_reset_link(),
            "site_name": "myTrafficData2.com",
        }
        text_content = render_to_string("accounts/password_reset.txt", context)
        html_content = render_to_string("accounts/password_reset.html", context)

        bcc = [issuer_mail]
        if issuer_mail is None or issuer_mail == self.email:
            bcc = None
        return self.email_user(
            _("Password reset on") + " MyTrafficData 2",
            text_content,
            bcc=bcc,
            html_message=html_content,
        )

    def get_password_reset_link(self):
        uid = urlsafe_base64_encode(force_bytes(self.pk))
        token = account_confirm_token_generator.make_token(self)
        return posixpath.join(
            settings.URL_CLIENT_APPLICATION,
            accounts_settings.ACCOUNTS_PASSWORD_RESET_URL.strip("/"),
            uid,
            token,
            "",
        )

    def get_configuration(self):
        try:
            return self.configuration
        except ObjectDoesNotExist:
            return Configuration.objects.create(user=self)

    @transaction.atomic
    def save(
        self, force_insert=False, force_update=False, using=None, update_fields=None
    ):
        super().save(
            force_insert=force_insert,
            force_update=force_update,
            using=using,
            update_fields=update_fields,
        )
        if self.organization and not self.organization.organization_admin_user:
            """
            First user assigned to an Organization
            is automatically an Organization's admin.
            """
            self.organization.organization_admin_user = self
            self.organization.save()
