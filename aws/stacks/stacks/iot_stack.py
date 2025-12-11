from aws_cdk import RemovalPolicy, aws_iot as iot, aws_iam as iam
from constructs import Construct

from stacks.base_stack import StackBase
from stacks.utils.common import create_policy_statement
from stacks.utils.iot import (
    aws_things_topic,
    aws_things_topic_filter,
    client_of_own_name,
    attach_policy_to_thing_group,
)
from stacks.utils.ssm import condition_ssm_param_defined
from stacks.utils.ssm_parameters import IoTStackParams

ARGOS_INSTRUMENT_TYPE_NAME = "ARGOS"


class IotStack(StackBase):
    stack_ssm_params: IoTStackParams = None

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)
        condition_ssm_param_defined(
            scope=self, parameter_name=self.ssm_params.base_iot_stack.stack_ready
        )

        """ Thing Type """
        argos_thing_type = iot.CfnThingType(
            self,
            f"{ARGOS_INSTRUMENT_TYPE_NAME}ThingType",
            thing_type_name=ARGOS_INSTRUMENT_TYPE_NAME,
            thing_type_properties=iot.CfnThingType.ThingTypePropertiesProperty(
                searchable_attributes=["serial", "environment"]
            ),
        )

        # RemovalPolicy.DESTROY will take 5+ minutes when deleting.
        # Thing Type needs to be deprecated and then deleted after 5 minutes
        # RemovalPolicy.RETAIN sometimes forgets that the thing type was created by it and returns error:
        # "Resource of type 'AWS::IoT::ThingType' with identifier 'ARGOS' already exists."
        argos_thing_type.apply_removal_policy(RemovalPolicy.DESTROY)

        """ Thing Group """
        argos_thing_group_id = f"{ARGOS_INSTRUMENT_TYPE_NAME}ThingGroup"
        argos_and_jobs_policy_id = f"{argos_thing_group_id}ArgosAndJobsPolicy"
        secure_tunneling_policy_id = f"{argos_thing_group_id}SecureTunnellingPolicy"

        argos_and_jobs_policy = iot.CfnPolicy(
            self,
            argos_and_jobs_policy_id,
            policy_name=argos_and_jobs_policy_id,
            policy_document=iam.PolicyDocument(
                statements=[
                    create_policy_statement(
                        ["iot:Connect"],
                        client_of_own_name(self),
                        sid="ConnectWithClientOfOwnName",
                    ),
                    create_policy_statement(
                        ["iot:Publish", "iot:RetainPublish"],
                        self.format_arn(
                            service="iot",
                            resource="topic",
                            resource_name="argos/devices/${iot:Connection.Thing.ThingName}/up/*",
                        ),
                    ),
                    create_policy_statement(
                        ["iot:Receive", "iot:Subscribe"],
                        self.format_arn(
                            service="iot",
                            resource="topicfilter",
                            resource_name="argos/devices/${iot:Connection.Thing.ThingName}/down/*",
                        ),
                    ),
                    create_policy_statement(
                        ["iot:Publish"],
                        aws_things_topic(self, "jobs/start-next"),
                        aws_things_topic(self, "jobs/*/update"),
                    ),
                    create_policy_statement(
                        ["iot:Subscribe", "iot:Receive"],
                        aws_things_topic_filter(self, "jobs/start-next/accepted"),
                        aws_things_topic_filter(self, "jobs/start-next/rejected"),
                        aws_things_topic_filter(self, "jobs/*/update/accepted"),
                        aws_things_topic_filter(self, "jobs/*/update/rejected"),
                        aws_things_topic_filter(self, "jobs/notify-next"),
                    ),
                ]
            ),
        )
        secure_tunneling_policy = iot.CfnPolicy(
            self,
            secure_tunneling_policy_id,
            policy_name=secure_tunneling_policy_id,
            policy_document=iam.PolicyDocument(
                statements=[
                    create_policy_statement(["iot:Connect"], client_of_own_name(self)),
                    create_policy_statement(
                        ["iot:Subscribe", "iot:Receive"],
                        aws_things_topic_filter(self, "tunnels/notify"),
                    ),
                ]
            ),
        )

        argos_thing_group = iot.CfnThingGroup(
            self,
            argos_thing_group_id,
            thing_group_name=ARGOS_INSTRUMENT_TYPE_NAME,
        )
        attach_policy_to_thing_group(
            self,
            policy_name=argos_and_jobs_policy.policy_name,
            thing_group_arn=argos_thing_group.attr_arn,
        )
        attach_policy_to_thing_group(
            self,
            policy_name=secure_tunneling_policy.policy_name,
            thing_group_arn=argos_thing_group.attr_arn,
        )

        self._final_steps()
