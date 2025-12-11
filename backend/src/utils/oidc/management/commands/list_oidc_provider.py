from django.core.management.base import BaseCommand

from utils.oidc.models import OidcProvider


class Command(BaseCommand):
    help = "List OIDC provider.\n" "Example: `./manage.py list_oidc_provider`"

    def handle(self, *args, **options):
        for provider in OidcProvider.objects.all():
            print(f"{provider.provider_id} ({provider.authorization_endpoint})")
        else:
            print("No provider found.")
