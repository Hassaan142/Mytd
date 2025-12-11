import datetime

from rest_framework_simplejwt.tokens import AccessToken


class EverlastingAccessToken(AccessToken):
    """Do not use!"""
    lifetime = datetime.timedelta(days=365*100)
