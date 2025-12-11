# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import datetime

import logging

import base64
import pytz
from Crypto.Hash import SHA256
from Crypto.PublicKey import RSA
from abc import ABCMeta, abstractmethod
from dj_rest_auth.jwt_auth import JWTCookieAuthentication
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.db.models import DEFERRED
from django.utils import timezone
from django.utils.functional import LazyObject
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.request import Request

from accounts.serializers import (
    ArgosDeviceAuthenticationDataSerializer,
    TusHookRequestSerializer,
)
from measuring.models import MeasuringInstrument
from measuring.utils.argos.encryption import (
    verify_decrypted_data_signature,
    ArgosSignatureException,
)
from organizations.models import Organization
from utils.tusd import tusd_files_exist


class LazyModel(LazyObject, metaclass=ABCMeta):
    """
    Organization object that is not evaluated until it is accessed
    """

    def __init__(self, *args, **kwargs):
        super().__init__()

        fields = self._get_model()._meta.concrete_fields
        if len(fields) >= len(args):
            for i, arg in enumerate(args):
                kwargs[fields[i].attname] = arg

        self.__dict__["_wrapped_kwargs"] = kwargs
        self.__dict__["_wrapped_refreshed"] = False
        self.__dict__["_wrapped_fields"] = [
            f.attname
            for f in fields
            if f.attname not in kwargs or kwargs[f.attname] == DEFERRED
        ]

    @abstractmethod
    def _get_model(self):
        """returns model class"""

    def _setup(self):
        kwargs = dict(self._wrapped_kwargs)
        kwargs.update({f: DEFERRED for f in self._wrapped_fields})
        self._wrapped = self._get_model()(**self._wrapped_kwargs)

    def __getattr__(self, item):
        if not self._wrapped_refreshed and item in self._wrapped_fields:
            if not self._wrapped:
                self._setup()
            self._wrapped.refresh_from_db(fields=self._wrapped_fields)
            self.__dict__["_wrapped_refreshed"] = True
        return super().__getattr__(item)


class LazyOrganization(LazyModel):
    """
    Organization object that is not evaluated until it is accessed
    """

    def _get_model(self):
        return Organization


class LazyUser(LazyModel):
    """
    User object that is not evaluated until it is accessed
    """

    def _get_model(self):
        return get_user_model()


class AuthenticatedNonUserClient(AnonymousUser):
    """Client that has been authenticated with a valid token but does not represent a user"""

    @property
    def is_authenticated(self):
        return True


class JSONWebTokenAuthentication(JWTCookieAuthentication):
    """
    Uses `JWTCookieAuthentication` for authentication but implement custom handling
    for using LazyModels and differ between user and non-user client.
    """

    def get_user(self, validated_token):
        if "uid" not in validated_token:
            return AuthenticatedNonUserClient()

        # Activating the user defined timezone is crucial for the analysis stuff (for datetime time
        # truncation, e.g. time casting or flooring by interval). There is no other way for effecting the
        # time zone for those operations.
        # As a "side effect" all serialized date times returned by the server are in the
        # activated timezone (which should actually not pose a problem since date times are
        # returned as an "absolute" point in time - that is - they are serialized in ISO 8601 format
        # containing the time zone designator).
        # Additionally, all date times send to the server are made aware with the activated timezone (which
        # should not pose any problem either).
        if validated_token["tz"]:
            timezone.activate(pytz.timezone(validated_token["tz"]))

        # Use LazyUser and accept that a user that is deactivated or deleted can still access the API
        # as long as the access token is not expired.
        return LazyUser(
            id=validated_token["uid"],
            email=validated_token["email"],
            is_superuser=validated_token["su"],
            organization=LazyOrganization(
                id=validated_token["oid"],
                role=validated_token["role"],
                timezone=validated_token["tz"],
                organization_admin_user=None
                if "oadmin" not in validated_token
                else LazyUser(id=validated_token["oadmin"]),
            ),
        )


class ArgosDirectDeviceAuthentication(BaseAuthentication):
    """Authentication for endpoints that can be accessed by ARGOS LTE devices directly"""

    www_authenticate_realm = "device"
    _auth_signature_prefix = "ARGOS "

    def _get_headers(
        self,
        request: Request,
    ) -> ArgosDeviceAuthenticationDataSerializer:
        return ArgosDeviceAuthenticationDataSerializer(
            data={
                "method": request.META.get("REQUEST_METHOD"),
                "uri": request.META.get("PATH_INFO"),
                "host": request.META.get("HTTP_HOST"),
                "device_serial": request.META.get("HTTP_DEVICE_SERIAL"),
                "date": request.META.get("HTTP_DATE"),
                "authorization": request.META.get("HTTP_AUTHORIZATION"),
            }
        )

    def _extra_checks_passed(self, request: Request):
        return True

    def authenticate(self, request: Request):
        if not self._extra_checks_passed(request):
            return None
        authentication_data_serializer = self._get_headers(request)
        if (
            not authentication_data_serializer
            or not authentication_data_serializer.is_valid(raise_exception=False)
        ):
            # TODO: Return 401 with serializer errors
            return None

        contents = {
            key: value
            for key, value in authentication_data_serializer.initial_data.items()
            if key != "authorization"
        }
        authorization = authentication_data_serializer.initial_data.get("authorization")

        if not authorization or not authorization.startswith(
            self._auth_signature_prefix
        ):
            return None
        # Full commit at this point, ARGOS prefix is found, no other authentication is relevant

        if None in contents.values():
            raise AuthenticationFailed("Header contents were not found.")

        # Date Check
        request_date = authentication_data_serializer.validated_data.get(
            "date"
        ).astimezone(timezone.get_fixed_timezone(0))
        utc_now1 = timezone.now()
        utc_now2 = datetime.datetime.utcnow()
        server_now = datetime.datetime.now()
        delta = utc_now1 - request_date

        # TODO Remove this later
        original_request_data: dict = request.data.get("http_request", {})
        original_request_headers: dict = original_request_data.get("header", {})
        actual_data_str = original_request_headers.get("date", [None])[0]
        m_data = {
            "req_data": request_date.isoformat(),
            "current1": utc_now1.isoformat(),
            "current2": utc_now2.isoformat(),
            "server_now": server_now.isoformat(),
            "actual_data_str": actual_data_str,
            "delta": delta.total_seconds(),
        }

        if delta.total_seconds() > settings.MAX_AGE_ACCEPTED:
            message = f"""Auth failed: {m_data}"""
            logging.error(message)
            raise AuthenticationFailed(
                f"Request header data is older than accepted limit of ({settings.MAX_AGE_ACCEPTED} seconds)."
            )

        try:
            measuring_device = MeasuringInstrument.objects.get(
                serial=contents.get("device_serial")
            )
        except MeasuringInstrument.DoesNotExist:
            raise AuthenticationFailed("Device with serial not found.")

        if not measuring_device.is_provision_completed:
            raise AuthenticationFailed("Device is not provisioned yet.")

        contents_list = [
            contents.get("method"),
            contents.get("uri"),
            contents.get("host"),
            contents.get("device_serial"),
            contents.get("date"),
        ]
        header_content = ";".join(contents_list)
        header_content_hash = SHA256.new(header_content.encode("utf-8"))
        authorization_signature = authorization[len(self._auth_signature_prefix) :]

        try:
            verify_decrypted_data_signature(
                public_key=RSA.importKey(measuring_device.device_public_key),
                data_hash=header_content_hash,
                signature=base64.b64decode(authorization_signature),
                raise_exception=True,
            )
        except ArgosSignatureException as ase:
            logging.error(f"Signature Failed: {header_content}")
            raise AuthenticationFailed(str(ase))

        return measuring_device, True

    def authenticate_header(self, request):
        return '{} realm="{}"'.format(
            self._auth_signature_prefix,
            self.www_authenticate_realm,
        )


class TusArgosDirectDeviceAuthentication(ArgosDirectDeviceAuthentication):
    def _get_headers(
        self,
        request: Request,
    ) -> ArgosDeviceAuthenticationDataSerializer:
        hook_serializer = TusHookRequestSerializer(data=request.data)
        return ArgosDeviceAuthenticationDataSerializer(
            data=hook_serializer.get_argos_device_authentication_data(
                raise_exception=False
            )
        )

    def _extra_checks_passed(self, request: Request):
        # Check if the call is tus:pre-create
        if request.META.get("HTTP_HOOK_NAME") != "pre-create":
            return False
        return True


class TUSPostFinishAuthentication(BaseAuthentication):
    def authenticate(self, request: Request):
        if request.META.get("HTTP_HOOK_NAME") != "post-finish":
            return None

        try:
            file_id = request.data.get("upload").get("id")
            device_serial = (
                request.data.get("http_request")
                .get("header")
                .get("device_serial", [None])[0]
            )
        except (AttributeError, KeyError, TypeError):
            return None

        try:
            measuring_device = MeasuringInstrument.objects.get(serial=device_serial)
        except MeasuringInstrument.DoesNotExist:
            return None

        return measuring_device, tusd_files_exist(file_id)
