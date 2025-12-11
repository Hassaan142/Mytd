#!/usr/bin/env python3
import typing

import aws_cdk as cdk

from stacks.argos_permanent_stack import ArgosPermanentStack
from stacks.aws_batch_argos_import_stack import AwsBatchArgosImportStack
from stacks.base_app_stack import BaseAppStack
from stacks.base_dns_stack import BaseDnsStack
from stacks.base_iot_stack import BaseIotStack
from stacks.base_networking_stack import BaseNetworkingStack
from stacks.base_stack import BaseStack, StackBase
from stacks.ec2_test_stack import EC2TestStack
from stacks.iot_stack import IotStack
from stacks.utils.cdk_config import aws_account_config, env_config, site_base_url
from stacks.utils.ssm_parameters import SsmParameters, SsmParamsBase

cdk_env = cdk.Environment(
    account=aws_account_config.account_id, region=aws_account_config.region
)
app = cdk.App()

print(f"Executing for environment: {env_config.target_env}")
print(f"Active profile (env variable): {env_config.aws_profile}")
print(f"Target domain: {site_base_url}")

ssm_params = SsmParameters()


def _stack(
    stack_cls: typing.Type[StackBase],
    stack_ssm_params: SsmParamsBase,
    env_agnostic: bool = True,
    **kwargs,
):
    """Stack factory method"""

    if not env_agnostic:
        print(f"WARNING: {stack_cls.__name__} is not env agnostic")

    return stack_cls(
        app,
        stack_cls.__name__,
        stack_ssm_params=stack_ssm_params,
        ssm_params=ssm_params,
        env=cdk_env if not env_agnostic else None,
        **kwargs,
    )


# TODO: make stacks env agnostic, take info from batch stack

if env_config.target_env == "prod":
    print(
        (
            "WARNING: The production environment is selected. Please take the following into account:\n"
            "  1. A lot of stacks are omitted because the production environment was initially set up without CDK.\n"
            "  2. The production environment is based on ECS and not EC2 and we "
            "currently do not have an ECS-based stack implementation.\n"
            "  3. The production stack cannot be deployed to a new environment.\n."
        )
    )
    iot_stack = _stack(IotStack, ssm_params.iot_stack)
    argos_permanent_stack = _stack(
        ArgosPermanentStack, ssm_params.argos_permanent_stack
    )
    aws_batch_argos_import_stack = _stack(
        AwsBatchArgosImportStack, ssm_params.aws_batch_argos_import_stack
    )

    """ Dependency Generation """
    argos_permanent_stack.add_dependency(iot_stack)

else:

    base_stack = _stack(BaseStack, ssm_params.base_stack)
    base_iot_stack = _stack(BaseIotStack, ssm_params.base_iot_stack, env_agnostic=False)
    base_dns_stack = _stack(BaseDnsStack, ssm_params.base_dns_stack, env_agnostic=False)
    base_networking_stack = _stack(
        BaseNetworkingStack, ssm_params.base_networking_stack, env_agnostic=False
    )
    base_app_stack = _stack(BaseAppStack, ssm_params.base_app_stack)
    iot_stack = _stack(IotStack, ssm_params.iot_stack)
    argos_permanent_stack = _stack(
        ArgosPermanentStack, ssm_params.argos_permanent_stack
    )
    ec2_test_stack = _stack(
        EC2TestStack,
        ssm_params.ec2_test_stack,
        env_agnostic=False,
        base_vpc=base_networking_stack.base_vpc,
    )
    aws_batch_argos_import_stack = _stack(
        AwsBatchArgosImportStack, ssm_params.aws_batch_argos_import_stack
    )

    """ Dependency Generation """
    base_stack_dependency_reason = (
        "Base stack is needed as it may have more stuff in the future"
    )

    # Base Stack Dependency. All stacks should rely on it
    base_app_stack.add_dependency(base_stack, base_stack_dependency_reason)
    base_dns_stack.add_dependency(base_stack, base_stack_dependency_reason)
    base_networking_stack.add_dependency(base_stack, base_stack_dependency_reason)
    base_iot_stack.add_dependency(base_stack, base_stack_dependency_reason)
    argos_permanent_stack.add_dependency(base_stack)

    base_dns_stack.add_dependency(base_networking_stack)

    base_iot_stack.add_dependency(base_dns_stack)
    iot_stack.add_dependency(base_iot_stack)

    argos_permanent_stack.add_dependency(iot_stack)

    aws_batch_argos_import_stack.add_dependency(base_app_stack)
    """
    Needs:
        - BaseNetworkingStack
            - Provided through BaseDnsStack
        - BaseDnsStack
            - Provided through ArgosPermanentStack
        - BaseAppStack
            - Provided through AwsBatchArgosImportStack
        - ArgosPermanentStack
        
    """
    ec2_test_stack.add_dependency(aws_batch_argos_import_stack)
    ec2_test_stack.add_dependency(argos_permanent_stack)

app.synth()
