from aws_cdk import (
    aws_iam as iam,
    aws_iot as iot,
    aws_ssm as ssm,
    aws_route53 as route53,
)
from constructs import Construct

from stacks.base_stack import StackBase
from stacks.utils.cdk_config import site_base_url
from stacks.utils.common import create_policy_statement
from stacks.utils.iot import get_iot_custom_endpoint
from stacks.utils.ssm_parameters import (
    BaseIoTStackParams,
)


class BaseIotStack(StackBase):
    stack_ssm_params: BaseIoTStackParams = None

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        """Enable IoT Logging"""
        iot_logging_role = iam.Role(
            self,
            id="IoTLoggingRole",
            role_name="IoTLoggingRole",
            assumed_by=iam.ServicePrincipal("iot.amazonaws.com"),
            inline_policies={
                "IoTLoggingRolePolicy": iam.PolicyDocument(
                    statements=[
                        create_policy_statement(
                            [
                                "logs:CreateLogGroup",
                                "logs:CreateLogStream",
                                "logs:PutLogEvents",
                                "logs:PutMetricFilter",
                                "logs:PutRetentionPolicy",
                            ],
                            self.format_arn(
                                service="logs", resource="log-group:AWSIotLogsV2:*"
                            ),
                            sid="EnableLogging",
                        ),
                    ]
                )
            },
        )

        # If logging was created manually, this command can be used to remove it or else we'll get
        # already-exists errors.
        # aws --profile mytd2-dev iot set-v2-logging-options --disable-all-logs
        iot.CfnLogging(
            self,
            "IoTEnableLogging",
            account_id=self.account,
            default_log_level="DEBUG",
            role_arn=iot_logging_role.role_arn,
        )

        hosted_zone_id = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_dns_stack.hosted_zone_id
        )
        hosted_zone_name = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_dns_stack.hosted_zone_name
        )
        hosted_zone = route53.HostedZone.from_hosted_zone_attributes(
            self,
            id="BaseHostedZone",
            hosted_zone_id=hosted_zone_id,
            zone_name=hosted_zone_name,
        )

        custom_iot_endpoint = get_iot_custom_endpoint(self)
        route53.CnameRecord(
            self,
            id="CustomIotEndpointToMytdDomainEndpoint",
            zone=hosted_zone,
            record_name="iot",
            domain_name=custom_iot_endpoint,
        )

        certificate_arn = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_dns_stack.certificate_arn
        )
        mytd2_domain_iot_endpoint = f"iot.{site_base_url}"
        iot.CfnDomainConfiguration(
            self,
            id="IoTDomainConfiguration",
            domain_configuration_name="IoTDomainConfiguration",
            domain_name=mytd2_domain_iot_endpoint,
            domain_configuration_status="ENABLED",
            service_type="DATA",
            tls_config=iot.CfnDomainConfiguration.TlsConfigProperty(
                security_policy="IoTSecurityPolicy_TLS13_1_2_2022_10"
            ),
            server_certificate_arns=[certificate_arn],
        )

        self._final_steps()
