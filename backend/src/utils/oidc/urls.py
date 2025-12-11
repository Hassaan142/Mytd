from django.urls import path
from .views import OidcCallbackView, OidcLoginView

app_name = "oidc"

urlpatterns = [
    path("<str:oidc_provider_id>/callback/", OidcCallbackView.as_view(), name="oidc-callback"),
    path("<str:oidc_provider_id>/login/", OidcLoginView.as_view(), name="oidc-login"),
]
