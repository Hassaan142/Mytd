import dataclasses
import os

import boto3

from helpers.defaults import (
    DEFAULT_DYNAMODB_COUNTING_STATES_TABLE_NAME,
    DEFAULT_DYNAMODB_DISCONTINUOUS_EVENTS_TABLE_NAME,
    DEFAULT_KINESIS_OUTPUT_STREAM_NAME,
    DEFAULT_S3_RAW_COUNTING_DATA_BUCKET_NAME,
    DEFAULT_SQS_RAW_EVENTS_QUEUE_NAME,
    DEFAULT_DYNAMODB_SORTING_STATES_TABLE_NAME,
)
from helpers.lambda_utils.exceptions import ImproperlyConfiguredLambdaConfiguration


def get_bool_env(key, default=None):
    value = os.environ.get(key, None)
    if value is None:
        return default
    if value.isdigit():
        return bool(int(value))
    return value.lower() == "true"


@dataclasses.dataclass
class LambdaConfiguration:
    debug: bool
    dynamodb_counting_states_shelf_name: str = None
    dynamodb_sorting_states_shelf_name: str = None
    dynamodb_discontinuous_events_shelf_name: str = None
    kinesis_output_stream_name: str = None
    sqs_raw_events_queue_url: str = None
    sqs_raw_events_queue_name: str = None
    s3_raw_counting_data_bucket_name: str = None
    s3_raw_counting_data_bucket_base: str = None
    aws_stack_region: str = None
    is_lambda_function: bool = None

    def __post_init__(self):
        # field_name: value
        defaults = {
            "dynamodb_counting_states_shelf_name": os.environ.get(
                "DYNAMODB_COUNTING_STATES_SHELF_NAME",
                DEFAULT_DYNAMODB_COUNTING_STATES_TABLE_NAME,
            ),
            "dynamodb_sorting_states_shelf_name": os.environ.get(
                "DYNAMODB_SORTING_STATES_SHELF_NAME",
                DEFAULT_DYNAMODB_SORTING_STATES_TABLE_NAME,
            ),
            "dynamodb_discontinuous_events_shelf_name": os.environ.get(
                "DYNAMODB_DISCONTINUOUS_EVENTS_SHELF_NAME",
                DEFAULT_DYNAMODB_DISCONTINUOUS_EVENTS_TABLE_NAME,
            ),
            "kinesis_output_stream_name": os.environ.get(
                "KINESIS_OUTPUT_STREAM_NAME",
                DEFAULT_KINESIS_OUTPUT_STREAM_NAME,
            ),
            "s3_raw_counting_data_bucket_name": os.environ.get(
                "S3_RAW_COUNTING_DATA_BUCKET_NAME",
                DEFAULT_S3_RAW_COUNTING_DATA_BUCKET_NAME.format(env="dev"),
            ),
            "s3_raw_counting_data_bucket_base": os.environ.get(
                "S3_RAW_COUNTING_DATA_BUCKET_BASE",
                "scheduled/",
            ),
            "aws_stack_region": os.environ.get(
                "AWS_STACK_REGION",
                "eu-central-1",
            ),
            "is_lambda_function": get_bool_env(
                "IS_LAMBDA_FUNCTION",
                False,
            ),
            "sqs_raw_events_queue_name": get_bool_env(
                "SQS_RAW_EVENTS_QUEUE_NAME",
                DEFAULT_SQS_RAW_EVENTS_QUEUE_NAME,
            ),
            "sqs_raw_events_queue_url": os.environ.get(
                "SQS_RAW_EVENTS_QUEUE_URL",
                None,
            ),
        }

        for field in dataclasses.fields(self):
            if not getattr(self, field.name, None) and field.name in defaults:
                setattr(self, field.name, defaults[field.name])

    @property
    def boto3_extra_client_kwargs(self):
        # Verify here doesn't really work because windows stores certs in registery rather than a directory
        # On windows, installing python-certifi-win32 seems to work
        # https://gitlab.com/alelec/pip-system-certs is supposed to be the latest and updated package that monkey
        #   patches SSL (requests, urllib, etc) to use system certificates bundle rather than Mozilla-curated CA
        #   bundle that certifi uses by default. But it didn't work on windows for some reason
        return (
            {
                "endpoint_url": "https://localstack.mytrafficdata2.dcdev",
                "verify": False,
                "aws_access_key_id": "test",
                "aws_secret_access_key": "test",
            }
            if self.debug
            else {}
        )
