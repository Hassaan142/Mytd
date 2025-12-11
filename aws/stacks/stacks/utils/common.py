import re

import typing
from aws_cdk import aws_iam as iam
from aws_cdk.aws_iam import IPrincipal


def camel_to_kebab(s: str):
    return re.sub(r"(?<!^)(?=[A-Z])", "-", s).lower()


def create_policy_statement(
    actions: typing.List[str],
    *resources: str,
    sid: str = None,
    effect: iam.Effect = iam.Effect.ALLOW,
    principals: typing.List[IPrincipal] = None
) -> iam.PolicyStatement:
    return iam.PolicyStatement(
        sid=sid,
        actions=actions,
        resources=list(resources),
        effect=effect,
        principals=principals,
    )
