from __future__ import annotations

import boto3
import typing
from aws_cdk import (
    Annotations,
    Fn,
    aws_route53 as route53,
    aws_certificatemanager as acm,
    aws_ec2 as ec2,
    aws_ssm as ssm,
    aws_servicediscovery as servicediscovery,
)
from constructs import Construct

from stacks.base_stack import StackBase
from stacks.utils.cdk_config import site_base_url
from stacks.utils.ssm import write_ssm_param
from stacks.utils.ssm_parameters import (
    BaseDnsStackParams,
)

if typing.TYPE_CHECKING:
    from mypy_boto3_route53 import Route53Client


class BaseDnsStack(StackBase):
    stack_ssm_params: BaseDnsStackParams = None

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)
        vpc_id = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_networking_stack.vpc_id
        )
        subnet_id_1 = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_networking_stack.vpc_subnet_id_1
        )
        subnet_id_2 = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_networking_stack.vpc_subnet_id_2
        )
        subnet_id_3 = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_networking_stack.vpc_subnet_id_3
        )

        """Route 53 Hosted Zone"""
        zone_domain_name = site_base_url
        route53_client: Route53Client = boto3.client("route53")
        _response = route53_client.list_hosted_zones()
        _hosted_zones = _response["HostedZones"]
        _zone_exists = False
        for _zone in _hosted_zones:
            if _zone["Name"] == f"{zone_domain_name}.":
                _zone_exists = True
                break

        # TODO: This can be automated a few ways. One option is to create the zone if not exists, and then trigger a
        #  lambda function in parent organization that updates the parent hosted zone to add the NS records needed for
        #  this hosted zone to be recognized. Not a high-priority task, though
        if not _zone_exists:
            raise Exception(
                f"Required hosted zone '{zone_domain_name}' does not exist!"
            )

        hosted_zone = route53.HostedZone.from_lookup(
            self,
            id=zone_domain_name,
            domain_name=zone_domain_name,
            private_zone=False,
        )

        certificate = acm.Certificate(
            self,
            id="Mytd2Certificate",
            certificate_name="Mytd2Certificate",
            domain_name=site_base_url,
            subject_alternative_names=[f"*.{site_base_url}"],
            validation=acm.CertificateValidation.from_dns(hosted_zone=hosted_zone),
        )

        # Private hosted zone
        vpc = ec2.Vpc.from_vpc_attributes(
            self,
            id="VPC",
            vpc_id=vpc_id,
            availability_zones=Fn.get_azs(),
            public_subnet_ids=[subnet_id_1, subnet_id_2, subnet_id_3],
        )

        # Acknowledge that we don't have correct azs and route tables ids
        Annotations.of(vpc).acknowledge_warning(
            "@aws-cdk/aws-ec2:vpcAttributeIsListTokenavailabilityZones"
        )
        Annotations.of(vpc).acknowledge_warning("@aws-cdk/aws-ec2:noSubnetRouteTableId")

        internal_dns_namespace_name = "mytd2.lan"
        internal_dns_namespace = servicediscovery.PrivateDnsNamespace(
            self,
            id=internal_dns_namespace_name,
            vpc=vpc,
            name=internal_dns_namespace_name,
        )

        write_ssm_param(
            scope=self,
            parameter_name=self.stack_ssm_params.hosted_zone_id,
            value=hosted_zone.hosted_zone_id,
        )
        write_ssm_param(
            scope=self,
            parameter_name=self.stack_ssm_params.hosted_zone_name,
            value=hosted_zone.zone_name,
        )
        write_ssm_param(
            scope=self,
            parameter_name=self.stack_ssm_params.certificate_arn,
            value=certificate.certificate_arn,
        )
        write_ssm_param(
            scope=self,
            parameter_name=self.stack_ssm_params.internal_dns_namespace_arn,
            value=internal_dns_namespace.namespace_arn,
        )
        write_ssm_param(
            scope=self,
            parameter_name=self.stack_ssm_params.internal_dns_namespace_id,
            value=internal_dns_namespace.namespace_id,
        )
        write_ssm_param(
            scope=self,
            parameter_name=self.stack_ssm_params.internal_dns_namespace_name,
            value=internal_dns_namespace.namespace_name,
        )

        self._final_steps()
