from django.core.exceptions import ValidationError
from django.db import models
from django.core.validators import URLValidator
from django.utils.translation import gettext_lazy as _
from django_cryptography.fields import encrypt

from utils.oidc.base import get_openid_config


class OidcProvider(models.Model):
    provider_id = models.CharField(_("Provider Id"), max_length=255)
    client_id = models.CharField(_("Client Id"), max_length=255)
    client_secret = encrypt(models.CharField(_("Provider secret"), max_length=255))
    discovery_url = models.CharField(
        _("Discovery url"), max_length=255, validators=[URLValidator()]
    )
    token_endpoint = models.CharField(
        _("Token endpoint"),
        max_length=255,
        validators=[URLValidator()],
        help_text=_(
            "Automatically discovered if not provided and discovery url is defined."
        ),
    )
    userinfo_endpoint = models.CharField(
        _("Userinfo endpoint"),
        max_length=255,
        validators=[URLValidator()],
        help_text=_(
            "Automatically discovered if not provided and discovery url is defined."
        ),
    )
    authorization_endpoint = models.CharField(
        _("Authorization endpoint"),
        max_length=255,
        validators=[URLValidator()],
        help_text=_(
            "Automatically discovered if not provided and discovery url is defined."
        ),
    )

    def __str__(self):
        return self.provider_id

    def clean(self):
        if not self.discovery_url:
            if (
                not self.token_endpoint
                or not self.userinfo_endpoint
                or not self.authorization_endpoint
            ):
                raise ValidationError(
                    _(
                        "Token endpoint, Userinfo endpoint and Authorization endpoint "
                        "must be set if Discovery URL is not provided."
                    )
                )

    def save(self, *args, **kwargs):
        self._obtain_oidc_provider_endpoints_from_discovery_url_if_necessary()
        super().save(*args, **kwargs)

    def _obtain_oidc_provider_endpoints_from_discovery_url_if_necessary(self):
        if not self.discovery_url:
            return

        if (
            self.token_endpoint
            and self.userinfo_endpoint
            and self.authorization_endpoint
        ):
            return

        oidc_config = get_openid_config(self.discovery_url)
        if not self.token_endpoint:
            self.token_endpoint = oidc_config["token_endpoint"]
        if not self.userinfo_endpoint:
            self.userinfo_endpoint = oidc_config["userinfo_endpoint"]
        if not self.authorization_endpoint:
            self.authorization_endpoint = oidc_config["authorization_endpoint"]
