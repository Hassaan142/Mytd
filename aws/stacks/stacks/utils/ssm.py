from aws_cdk import aws_ssm as ssm, CfnCondition, Fn
from constructs import Construct


def condition_ssm_param_defined(scope: Construct, parameter_name: str):
    stack_ready = ssm.StringParameter.from_string_parameter_name(
        scope, parameter_name, parameter_name
    ).string_value

    return CfnCondition(
        scope,
        f"IsDefined{parameter_name}",
        expression=Fn.condition_equals(stack_ready, "1"),
    )


def write_ssm_param(
    scope: Construct, parameter_name: str, value: str, description: str = None
):
    return ssm.StringParameter(
        scope,
        id=parameter_name,
        parameter_name=parameter_name,
        string_value=value,
        description=description,
    )
