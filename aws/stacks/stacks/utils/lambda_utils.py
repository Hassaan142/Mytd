from aws_cdk import aws_lambda as _lambda, Stack

from stacks.utils.common import create_policy_statement


def lambda_logging_policy_statement(stack: Stack, function_name: str):
    return create_policy_statement(
        [
            "logs:CreateLogGroup",
            "logs:CreateLogStream",
            "logs:PutLogEvents",
        ],
        stack.format_arn(
            service="logs",
            resource="log-group:",
            resource_name=f"aws/lambda/{function_name}:*",
        ),
        sid="CreateLogs",
    )


def get_lambda_code(directory: str, file: str, target: str, asset_name: str):
    return _lambda.DockerImageCode.from_image_asset(
        directory=directory,
        file=file,
        target=target,
        asset_name=asset_name,
    )
