import abc
from dataclasses import dataclass

base_path = "/mytd2/config/stacks"


def ssm_param(stack_name, parameter_name) -> str:
    return f"{base_path}/{stack_name}/{parameter_name}"


class SsmParamsBase(metaclass=abc.ABCMeta):
    stack_name: str = None

    @property
    def stack_ready(self) -> str:
        return ssm_param(self.stack_name, "stack_ready")


@dataclass(frozen=True)
class BaseStackParams(SsmParamsBase):
    stack_name: str = "base"


@dataclass(frozen=True)
class BaseIoTStackParams(SsmParamsBase):
    stack_name: str = "base/iot"


@dataclass(frozen=True)
class BaseDnsStackParams(SsmParamsBase):
    stack_name: str = "base/dns"
    hosted_zone_id: str = ssm_param(stack_name, "hosted_zone_id")
    hosted_zone_name: str = ssm_param(stack_name, "hosted_zone_name")
    internal_dns_namespace_arn: str = ssm_param(
        stack_name, "internal_dns_namespace_arn"
    )
    internal_dns_namespace_id: str = ssm_param(stack_name, "internal_dns_namespace_id")
    internal_dns_namespace_name: str = ssm_param(
        stack_name, "internal_dns_namespace_name"
    )
    certificate_arn: str = ssm_param(stack_name, "certificate_arn")


@dataclass(frozen=True)
class BaseAppStackParams(SsmParamsBase):
    stack_name: str = "base/app"
    repository_arn: str = ssm_param(stack_name, "repository_arn")
    repository_uri: str = ssm_param(stack_name, "repository_uri")
    repository_policy_name: str = ssm_param(stack_name, "repository_policy_name")
    deploy_bucket_policy_arn: str = ssm_param(stack_name, "deploy_bucket_policy_arn")
    deploy_bucket_policy_name: str = ssm_param(stack_name, "deploy_bucket_policy_name")
    static_bucket_policy_arn: str = ssm_param(stack_name, "static_bucket_policy_arn")
    static_bucket_policy_name: str = ssm_param(stack_name, "static_bucket_policy_name")
    media_bucket_policy_arn: str = ssm_param(stack_name, "media_bucket_policy_arn")
    media_bucket_policy_name: str = ssm_param(stack_name, "media_bucket_policy_name")
    app_runner_policy_name: str = ssm_param(stack_name, "app_runner_policy_name")


@dataclass(frozen=True)
class BaseNetworkingStackParams(SsmParamsBase):
    stack_name: str = "base/networking"
    vpc_id = ssm_param(stack_name, "vpc_id")
    vpc_cidr = ssm_param(stack_name, "vpc_cidr")
    vpc_subnet_id_1 = ssm_param(stack_name, "vpc_subnet_id_1")
    vpc_subnet_id_2 = ssm_param(stack_name, "vpc_subnet_id_2")
    vpc_subnet_id_3 = ssm_param(stack_name, "vpc_subnet_id_3")


@dataclass(frozen=True)
class ArgosPermanentStackParams(SsmParamsBase):
    stack_name: str = "argos_permanent"
    raw_data_bucket_read_policy_arn: str = ssm_param(
        stack_name, "raw_data_bucket_read_policy_arn"
    )
    raw_data_bucket_read_policy_name: str = ssm_param(
        stack_name, "raw_data_bucket_read_policy_name"
    )
    argos_kcl_managed_policy_arn: str = ssm_param(
        stack_name, "argos_kcl_managed_policy_arn"
    )
    argos_kcl_managed_policy_name: str = ssm_param(
        stack_name, "argos_kcl_managed_policy_name"
    )


@dataclass(frozen=True)
class EC2TestStackParams(SsmParamsBase):
    stack_name: str = "ec2_test"
    instance_id: str = ssm_param(stack_name, "instance_id")


@dataclass(frozen=True)
class IoTStackParams(SsmParamsBase):
    stack_name: str = "iot"


@dataclass(frozen=True)
class AwsBatchArgosImportStackParams(SsmParamsBase):
    stack_name: str = "aws_batch_argos_import"
    argos_import_jobs_policy_name = ssm_param(
        stack_name, "argos_import_jobs_policy_name"
    )


@dataclass(frozen=True)
class SsmParameters:
    base_stack: BaseStackParams = BaseStackParams()
    base_iot_stack: BaseIoTStackParams = BaseIoTStackParams()
    base_dns_stack: BaseDnsStackParams = BaseDnsStackParams()
    base_networking_stack: BaseNetworkingStackParams = BaseNetworkingStackParams()
    base_app_stack: BaseAppStackParams = BaseAppStackParams()
    argos_permanent_stack: ArgosPermanentStackParams = ArgosPermanentStackParams()
    ec2_test_stack: EC2TestStackParams = EC2TestStackParams()
    iot_stack: IoTStackParams = IoTStackParams()
    aws_batch_argos_import_stack: AwsBatchArgosImportStackParams = (
        AwsBatchArgosImportStackParams()
    )
