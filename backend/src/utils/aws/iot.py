import boto3
import typing
from arnparse import arnparse
from botocore.exceptions import ClientError
from dataclasses import dataclass
from django.conf import settings
from django.http import HttpResponse
from django.utils.decorators import method_decorator
from functools import wraps
from rest_framework import status

if typing.TYPE_CHECKING:
    from mypy_boto3_iot import IoTClient as IoTClientStub


def aws_iot_http_confirm_decorator(function=None):
    """
    Decorator that handles AWS IoTCore topic Rule confirmation:
    https://docs.aws.amazon.com/iot/latest/developerguide/rule-destination.html
    """

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if (
                request.method.lower() != "post"
                or "confirmationToken" not in request.GET
            ):
                return view_func(request, *args, **kwargs)
            client = boto3.client("iot", settings.AWS_DEFAULT_REGION)
            try:
                client.confirm_topic_rule_destination(
                    confirmationToken=request.GET.get("confirmationToken", None)
                )
            except ClientError as exc:
                return HttpResponse(str(exc), status=status.HTTP_400_BAD_REQUEST)

            return HttpResponse(status=status.HTTP_200_OK)

        return _wrapped_view

    if function:
        return decorator(function)
    return decorator


aws_iot_http_confirm_dispatch_method_decorator = method_decorator(
    aws_iot_http_confirm_decorator(), name="dispatch"
)


@dataclass(frozen=True)
class IotEntity:
    arn: str
    id: str


@dataclass(frozen=True)
class IotNamedEntity(IotEntity):
    name: str


@dataclass(frozen=True)
class IotThingType(IotNamedEntity):
    pass


@dataclass(frozen=True)
class IotThingGroup(IotNamedEntity):
    pass


@dataclass(frozen=True)
class IotThing(IotNamedEntity):
    pass


@dataclass(frozen=True)
class IotCertificate(IotEntity):
    pem: str


class IoTClient:
    def __init__(self):
        self._client: IoTClientStub = boto3.client("iot", settings.AWS_DEFAULT_REGION)

    def create_thing_type(
        self,
        name: str,
        searchable_attributes: typing.List = None,
        description: str = "",
    ) -> IotThingType:
        # noinspection PyTypeChecker
        resp = self._client.create_thing_type(
            thingTypeName=name,
            thingTypeProperties={
                "thingTypeDescription": description or "",
                "searchableAttributes": searchable_attributes or [],
            },
        )
        return IotThingType(
            name=resp["thingTypeName"], arn=resp["thingTypeArn"], id=resp["thingTypeId"]
        )

    def get_thing_type(self, name: str) -> IotThingType:
        resp = self._client.describe_thing_type(thingTypeName=name)
        return IotThingType(
            name=resp["thingTypeName"], arn=resp["thingTypeArn"], id=resp["thingTypeId"]
        )

    def create_thing_group(self, name: str) -> IotThingGroup:
        resp = self._client.create_thing_group(thingGroupName=name)
        return IotThingGroup(
            name=resp["thingGroupName"],
            arn=resp["thingGroupArn"],
            id=resp["thingGroupId"],
        )

    def get_thing_group(self, name: str) -> IotThingGroup:
        resp = self._client.describe_thing_group(thingGroupName=name)
        return IotThingGroup(
            name=resp["thingGroupName"],
            arn=resp["thingGroupArn"],
            id=resp["thingGroupId"],
        )

    def create_thing(
        self,
        name: str,
        thing_type: typing.Optional[IotThingType] = None,
        group: typing.Optional[IotThingGroup] = None,
        attributes: typing.Optional[typing.Mapping[str, str]] = None,
    ) -> IotThing:
        # noinspection PyTypeChecker
        resp = self._client.create_thing(
            thingName=name,
            thingTypeName=None if not thing_type else thing_type.name,
            attributePayload={"attributes": attributes or {}},
        )
        thing = IotThing(
            name=resp["thingName"], arn=resp["thingArn"], id=resp["thingId"]
        )

        if group:
            self._client.add_thing_to_thing_group(
                thingGroupName=group.name,
                thingGroupArn=group.arn,
                thingName=thing.name,
                thingArn=thing.arn,
                overrideDynamicGroups=False,
            )

        return thing

    def create_certificate_for_thing(self, thing: IotThing, csr: str):
        resp = self._client.create_certificate_from_csr(
            certificateSigningRequest=csr, setAsActive=True
        )
        cert = IotCertificate(
            arn=resp["certificateArn"],
            id=resp["certificateId"],
            pem=resp["certificatePem"],
        )
        self._client.attach_thing_principal(thingName=thing.name, principal=cert.arn)

        return cert

    def revoke_certificates_for_thing(self, thing: IotThing):
        resp = self._client.list_thing_principals(thingName=thing.name)
        for principal_arn in resp["principals"]:
            arn = arnparse(principal_arn)
            if (
                arn.resource_type == "cert"
                and self._client.describe_certificate(certificateId=arn.resource)[
                    "certificateDescription"
                ]["status"]
                != "REVOKED"
            ):
                self._client.update_certificate(
                    certificateId=arn.resource, newStatus="REVOKED"
                )

    def get_latest_active_certificate_for_thing(self, thing: IotThing):
        """Returns None if no ACTIVE certificate exists for the thing else returns the
        certificate that is valid for the longest period of time.
        """
        resp = self._client.list_thing_principals(thingName=thing.name)
        certificates = []
        for principal_arn in resp["principals"]:
            arn = arnparse(principal_arn)
            if arn.resource_type != "cert":
                continue

            certificate = self._client.describe_certificate(certificateId=arn.resource)[
                "certificateDescription"
            ]
            if certificate["status"] != "ACTIVE":
                continue

            certificates.append(certificate)

        if not certificates:
            return None

        max_valid_certificate = max(
            certificates, key=lambda x: x["validity"]["notAfter"]
        )
        # noinspection PyTypeChecker
        return IotCertificate(
            arn=max_valid_certificate["certificateArn"],
            id=max_valid_certificate["certificateId"],
            pem=max_valid_certificate["certificatePem"],
        )

    def remove_thing(self, name: str):
        try:
            self._client.delete_thing(thingName=name)
        except self._client.exceptions.ResourceNotFoundException:
            pass
