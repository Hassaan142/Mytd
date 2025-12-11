from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.gis.geos import Point
from django.core.management.base import BaseCommand
from django.db import models, transaction
from django_cryptography.fields import EncryptedMixin
from faker import Faker

from accounts.conf import settings as accounts_settings
from billing.models import Invoice
from organizations.models import Organization


def scrub_encrypted_fields(model_class: type[models.Model]):
    encrypted_fields: list[EncryptedMixin] = [
        field
        for field in model_class._meta.get_fields()
        if issubclass(field.__class__, EncryptedMixin)
    ]
    if not encrypted_fields:
        return

    model_instances = model_class.objects.all()
    for instance in model_instances:
        for field in encrypted_fields:
            setattr(instance, field.name, settings.SENSITIVE_DATA_REPLACEMENT)

    model_class.objects.bulk_update(
        model_instances, [field.name for field in encrypted_fields]
    )


def scrub_organization_data():
    fake = Faker()
    Faker.seed(41)
    update_organizations = []
    for o in Organization.objects.all():
        o.name = fake.company()
        o.unit = ""
        o.coordinates = Point(float(fake.longitude()), float(fake.latitude()))
        o.timezone = fake.timezone()
        o.homepage = fake.url()
        o.phone = fake.phone_number()
        o.logo = o.logo_width = o.logo_height = None
        o.address_street = fake.street_address()
        o.address_postal_code = fake.postcode()
        o.address_city = fake.city()
        o.address_region = ""
        o.address_country_code = fake.country_code()
        update_organizations.append(o)

    Organization.objects.bulk_update(
        update_organizations,
        [
            "name",
            "unit",
            "coordinates",
            "timezone",
            "homepage",
            "phone",
            "logo",
            "address_street",
            "address_postal_code",
            "address_city",
            "address_region",
            "address_country_code",
        ],
    )

    fake = Faker()
    Faker.seed(41)
    update_users = []
    fake_emails = []
    User = get_user_model()
    for i, user in enumerate(
        User.objects.all().exclude(
            email=accounts_settings.ACCOUNTS_DJANGO_SUPERUSER_EMAIL
        )
    ):
        user.first_name = fake.first_name()
        user.last_name = fake.last_name()
        user.email = f"{i}@fake.com"
        update_users.append(user)
        fake_emails.append(fake.company_email())

    User.objects.bulk_update(update_users, ["first_name", "last_name", "email"])

    for user, fake_email in zip(update_users, fake_emails):
        user.email = fake_email
    User.objects.bulk_update(update_users, ["email"])

    fake = Faker()
    Faker.seed(41)
    update_invoices = []
    for i in Invoice.objects.all():
        i.measurement_creator_email = fake.company_email()
        i.measurement_creator_first_name = fake.first_name()
        i.measurement_creator_last_name = fake.last_name()
        i.measurement_owner_name = fake.company()
        i.measurement_owner_parent_distributor_name = fake.company()
        i.save()

    Invoice.objects.bulk_update(
        update_invoices,
        [
            "measurement_creator_email",
            "measurement_creator_first_name",
            "measurement_creator_last_name",
            "measurement_owner_name",
            "measurement_owner_parent_distributor_name",
        ],
    )


def reset_superuser_password():
    User = get_user_model()
    try:
        u = User.objects.get(email=accounts_settings.ACCOUNTS_DJANGO_SUPERUSER_EMAIL)
    except User.DoesNotExist:
        return
    u.set_password(accounts_settings.ACCOUNTS_DJANGO_SUPERUSER_PASSWORD_FOR_DEBUG)
    u.save()


class Command(BaseCommand):
    help = "Scrub sensitive fields by replacing them with random values"

    def handle(self, *args, **options):
        self.stdout.write("Command is running")

        with transaction.atomic():
            [scrub_encrypted_fields(model_class) for model_class in apps.get_models()]
            scrub_organization_data()
            reset_superuser_password()
            self.stdout.write(
                self.style.SUCCESS("Encrypted fields scrubbed successfully.")
            )
