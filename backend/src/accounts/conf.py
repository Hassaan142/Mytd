from django.conf import settings
from appconf import AppConf


class AccountsAppConf(AppConf):
    DJANGO_SUPERUSER_EMAIL = "sales@datacollect.com"
    DJANGO_SUPERUSER_PASSWORD_FOR_DEBUG = "datacollect"

    DEFAULT_UNUSABLE_PASSWORD_IF_DEBUG = "datacollect"

    PASSWORD_RESET_URL = "auth/setPassword"
    CONFIRM_URL = "auth/confirm"

    BILLING_EMAIL = "sales_mytd2@datacollect.com"

    SECRET_KEY_SUPERUSER_PASSWORD = "mytd2/accounts/superuser-password"
