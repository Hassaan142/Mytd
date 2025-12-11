from django.apps import AppConfig


class OrganizationsConfig(AppConfig):
    name = 'organizations'
    verbose_name = "Organizations"

    def ready(self):
        import organizations.signals  # noqa