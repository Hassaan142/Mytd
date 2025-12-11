import typing

from aws_cdk import (
    aws_dynamodb as dynamodb,
    RemovalPolicy,
)
from constructs import Construct


def dynamo_db_table(
    scope: Construct,
    table_name: str,
    partition_key: str,
    sort_key: typing.Optional[str],
    delete_protected: bool = False,
    billing_mode: dynamodb.BillingMode = dynamodb.BillingMode.PAY_PER_REQUEST,
    ttl_attribute_name: str = None,
) -> dynamodb.Table:
    return dynamodb.Table(
        scope=scope,
        id=table_name,
        table_name=table_name,
        partition_key=dynamodb.Attribute(
            name=partition_key, type=dynamodb.AttributeType.STRING
        ),
        sort_key=dynamodb.Attribute(name=sort_key, type=dynamodb.AttributeType.STRING)
        if sort_key
        else None,
        deletion_protection=delete_protected,
        billing_mode=billing_mode,
        removal_policy=RemovalPolicy.DESTROY,
        time_to_live_attribute=ttl_attribute_name,
    )
