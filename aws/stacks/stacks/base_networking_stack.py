import ipaddress
from aws_cdk import aws_ec2 as ec2
from constructs import Construct

from stacks.base_stack import StackBase
from stacks.utils.ssm import write_ssm_param
from stacks.utils.ssm_parameters import (
    BaseNetworkingStackParams,
)


class BaseNetworkingStack(StackBase):
    stack_ssm_params: BaseNetworkingStackParams = None
    base_vpc: ec2.Vpc

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)
        """ VPC """
        vpc_name = "Base"
        base_vpc = ec2.Vpc(
            self,
            id=vpc_name,
            vpc_name=vpc_name,
            ip_addresses=ec2.IpAddresses.cidr("10.0.0.0/16"),
            create_internet_gateway=True,
            enable_dns_support=True,
            enable_dns_hostnames=True,
            availability_zones=self.availability_zones,
            nat_gateway_provider=None,
            nat_gateways=None,
            subnet_configuration=[
                ec2.SubnetConfiguration(
                    name=f"PublicSubnet",
                    subnet_type=ec2.SubnetType.PUBLIC,
                    cidr_mask=24,
                ),
            ],
            vpn_gateway_asn=None,
        )

        [
            write_ssm_param(
                self,
                getattr(self.stack_ssm_params, f"vpc_subnet_id_{index + 1}"),
                public_subnet.subnet_id,
            )
            for index, public_subnet in enumerate(base_vpc.public_subnets)
        ]

        write_ssm_param(self, self.stack_ssm_params.vpc_id, base_vpc.vpc_id)
        write_ssm_param(self, self.stack_ssm_params.vpc_cidr, base_vpc.vpc_cidr_block)

        self.base_vpc = base_vpc
        self._final_steps()
