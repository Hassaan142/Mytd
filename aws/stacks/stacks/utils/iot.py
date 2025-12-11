from aws_cdk import Stack, custom_resources


def get_iot_custom_endpoint(stack: Stack):
    # noinspection PyTypeChecker
    return custom_resources.AwsCustomResource(
        stack,
        "CustomIoTEndpoint",
        on_create=custom_resources.AwsSdkCall(
            service="Iot",
            action="describeEndpoint",
            parameters={"endpointType": "iot:Data-ATS"},
            physical_resource_id=custom_resources.PhysicalResourceId.from_response(
                "endpointAddress"
            ),
        ),
        policy=custom_resources.AwsCustomResourcePolicy.from_sdk_calls(
            resources=custom_resources.AwsCustomResourcePolicy.ANY_RESOURCE
        ),
    ).get_response_field("endpointAddress")


def client_of_own_name(stack: Stack) -> str:
    return stack.format_arn(
        service="iot",
        resource="client",
        resource_name="${iot:Connection.Thing.ThingName}",
    )


def aws_things_topic(stack: Stack, topic_suffix: str) -> str:
    return stack.format_arn(
        service="iot",
        resource="topic",
        resource_name=f"$aws/things/${{iot:Connection.Thing.ThingName}}/{topic_suffix}",
    )


def aws_things_topic_filter(stack: Stack, topic_suffix: str) -> str:
    return stack.format_arn(
        service="iot",
        resource="topicfilter",
        resource_name=f"$aws/things/${{iot:Connection.Thing.ThingName}}/{topic_suffix}",
    )


def attach_policy_to_thing_group(stack: Stack, policy_name: str, thing_group_arn: str):
    # noinspection PyTypeChecker
    custom_resources.AwsCustomResource(
        stack,
        f"AttachPolicy{policy_name}",
        on_create=custom_resources.AwsSdkCall(
            service="Iot",
            action="attachPolicy",
            parameters={
                "target": thing_group_arn,
                "policyName": policy_name,
            },
            physical_resource_id=custom_resources.PhysicalResourceId.of(policy_name),
        ),
        policy=custom_resources.AwsCustomResourcePolicy.from_sdk_calls(
            resources=custom_resources.AwsCustomResourcePolicy.ANY_RESOURCE
        ),
    )
