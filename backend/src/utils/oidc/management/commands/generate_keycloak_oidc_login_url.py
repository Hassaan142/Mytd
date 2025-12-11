from authlib.integrations.requests_client import OAuth2Session
from django.core.management.base import BaseCommand, CommandError

from utils.oidc.base import get_oidc_redirect_uri
from utils.oidc.models import OidcProvider


class Command(BaseCommand):
    help = (
        "Generate login URL for keycloak (OIDC standard flow).\n"
        "Example: `./manage.py generate_keycloak_oidc_login_url sds`"
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "provider_id",
            type=str,
            help="OpenId connect provider Id, for example sds",
        )

    def handle(self, *args, **options):
        oidc_provider_id = options["provider_id"]

        try:
            oidc_provider = OidcProvider.objects.get(provider_id=oidc_provider_id)
        except OidcProvider.DoesNotExist:
            raise CommandError(f"Provider with Id {oidc_provider_id} not found")

        oauth = OAuth2Session(
            oidc_provider.client_id,
            oidc_provider.client_secret,
            redirect_uri=get_oidc_redirect_uri(oidc_provider_id),
        )
        authorization_url, _ = oauth.create_authorization_url(
            oidc_provider.authorization_endpoint,
            scope="openid",
        )

        print(authorization_url)
