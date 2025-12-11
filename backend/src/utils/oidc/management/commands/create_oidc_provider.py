from django.core.management.base import BaseCommand, CommandError
from utils.oidc.models import OidcProvider
import getpass


class Command(BaseCommand):
    help = "Create a new OidcProvider."

    def handle(self, *args, **options):
        provider_id = input("Enter provider ID: ").strip()
        client_id = input("Enter client ID: ").strip()
        client_secret = getpass.getpass("Enter client secret: ").strip()
        discovery_url = input(
            "Enter discovery URL (or leave blank to provide endpoints manually): "
        ).strip()

        if not discovery_url:
            token_endpoint = input("Enter token endpoint: ").strip()
            userinfo_endpoint = input("Enter userinfo endpoint: ").strip()
            authorization_endpoint = input("Enter authorization endpoint: ").strip()
            discovery_url = (
                None  # Ensure discovery_url is None if endpoints are provided
            )
        else:
            token_endpoint = None
            userinfo_endpoint = None
            authorization_endpoint = None

        if not provider_id or not client_id or not client_secret:
            raise CommandError(
                "provider_id, client_id, and client_secret are required fields."
            )

        if not discovery_url and (
            not token_endpoint or not userinfo_endpoint or not authorization_endpoint
        ):
            raise CommandError(
                "Either discovery_url or all of token_endpoint, userinfo_endpoint, and authorization_endpoint must be provided."
            )

        try:
            oidc_provider = OidcProvider(
                provider_id=provider_id,
                client_id=client_id,
                client_secret=client_secret,
                discovery_url=discovery_url,
                token_endpoint=token_endpoint,
                userinfo_endpoint=userinfo_endpoint,
                authorization_endpoint=authorization_endpoint,
            )
            oidc_provider.save()
            self.stdout.write(
                self.style.SUCCESS(
                    f"Successfully created OidcProvider with provider_id {provider_id}"
                )
            )
        except Exception as e:
            raise CommandError(f"Error creating OidcProvider: {e}")
