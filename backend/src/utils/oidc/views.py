import logging

from authlib.common.errors import AuthlibHTTPError
from authlib.integrations.base_client import OAuthError
from authlib.integrations.requests_client import OAuth2Session
from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from rest_framework import status
from rest_framework.exceptions import ValidationError, PermissionDenied, AuthenticationFailed
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.serializers import MyTokenObtainPairSerializer
from organizations.models import Customer
from utils.oidc.base import get_oidc_redirect_uri
from utils.oidc.models import OidcProvider
from utils.oidc.serializer import OidcCallbackSerializer

logger = logging.getLogger(__name__)


class OidcLoginView(View):
    def get(self, request, oidc_provider_id):
        # Retrieve the OIDC provider information
        oidc_provider = get_object_or_404(OidcProvider, provider_id=oidc_provider_id)

        # Initialize OAuth2Session
        oauth = OAuth2Session(
            oidc_provider.client_id,
            oidc_provider.client_secret,
            redirect_uri=get_oidc_redirect_uri(oidc_provider_id),
        )

        # Generate the authorization URL
        authorization_url, _ = oauth.create_authorization_url(
            oidc_provider.authorization_endpoint,
            scope="openid",
        )

        # Redirect to the authorization URL
        return redirect(authorization_url)


class OidcCallbackView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request, *args, **kwargs):
        oidc_provider_id = kwargs.get("oidc_provider_id")
        try:
            oidc_provider = OidcProvider.objects.get(provider_id=oidc_provider_id)
        except OidcProvider.DoesNotExist:
            raise Http404(f"Oidc Provider with Id {oidc_provider_id} not found")

        serializer = OidcCallbackSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        redirect_uri = serializer.validated_data["redirect_uri"]

        token_endpoint = oidc_provider.token_endpoint
        userinfo_endpoint = oidc_provider.userinfo_endpoint

        oauth = OAuth2Session(
            oidc_provider.client_id,
            oidc_provider.client_secret,
            redirect_uri=get_oidc_redirect_uri(oidc_provider_id),
        )
        try:
            token = oauth.fetch_token(
                token_endpoint, authorization_response=redirect_uri
            )
        except (OAuthError, AuthlibHTTPError) as exc:
            logger.warning(f"Fetching OIDC token failed: {str(exc)}")
            raise ValidationError(exc, code="oauth_error")

        oauth = OAuth2Session(
            oidc_provider.client_id, oidc_provider.client_secret, token=token
        )
        response = oauth.get(userinfo_endpoint)
        if response.status_code != 200:
            msg = (
                f"OIDC authorization failed ){oidc_provider_id}): "
                f"Error fetching user info: {response.status_code} - {response.text}"
            )
            logger.warning(msg)
            raise PermissionDenied(msg, code="oauth_error")

        user_info = response.json()

        try:
            customer = Customer.objects.get(
                master_data_id=user_info["mytd2_customer_id"],
            )
        except Customer.DoesNotExist as exc:
            logger.warning(f"Customer not found: {str(exc)}")
            raise ValidationError(exc, code="customer_not_found")

        if not customer.is_valid:
            logger.warning(f"Customer not active.")
            raise AuthenticationFailed("Customer not active")

        user_model = get_user_model()
        try:
            user, _ = user_model.objects.update_or_create(
                email=user_info["email"],
                organization=customer,
                defaults={
                    "first_name": user_info["given_name"],
                    "last_name": user_info["family_name"],
                    "is_active": True,
                }
            )
        except IntegrityError as exc:
            logger.warning(f"Can not update or create user: {str(exc)}")
            raise ValidationError(exc, code="user_integrity_error")

        mytd2_refresh = MyTokenObtainPairSerializer.get_token(user)
        token_data = {
            "refresh": str(mytd2_refresh),
            "access": str(mytd2_refresh.access_token),
        }

        return Response(data=token_data, status=status.HTTP_200_OK)
