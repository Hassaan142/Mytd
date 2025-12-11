import os
from aws_cdk import (
    aws_iot as iot,
    aws_iam as iam,
    aws_kinesis as kinesis,
    aws_dynamodb as dynamodb,
    aws_lambda as _lambda,
    aws_lambda_event_sources as lambda_events,
    aws_s3 as s3,
    aws_sqs as sqs,
    Duration,
    RemovalPolicy,
)
from constructs import Construct

from stacks.base_stack import StackBase
from stacks.utils.argos_permanent import get_lambda_env
from stacks.utils.cdk_config import (
    env_config,
    BASE_DIR,
    aws_account_config,
    get_env_aware_string,
)
from stacks.utils.common import create_policy_statement
from stacks.utils.dynamodb import dynamo_db_table
from stacks.utils.lambda_utils import get_lambda_code, lambda_logging_policy_statement
from stacks.utils.ssm import write_ssm_param
from stacks.utils.ssm_parameters import ArgosPermanentStackParams

env = os.environ.get


class ArgosPermanentStack(StackBase):
    stack_ssm_params: ArgosPermanentStackParams

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        # TODO: This needs to clear or redeploy ArgosKinesisConsumer table
        #   Might be okay if this stack can become a dependency of ECS and ECS is always redeployed after this one.
        #   In this case, we can defined ArgosKinesisConsumer table here
        super().__init__(scope, construct_id, **kwargs)

        """AWS Kinesis"""
        kinesis_input_stream = kinesis.Stream(
            self,
            id="ArgosPermanentRawMessages",
            stream_name="ArgosPermanentRawMessages",
            retention_period=Duration.hours(168),
            stream_mode=kinesis.StreamMode.ON_DEMAND,
        )

        kinesis_output_stream = kinesis.Stream(
            self,
            id="ArgosPermanentPassages",
            stream_name="ArgosPermanentPassages",
            retention_period=Duration.hours(168),
            stream_mode=kinesis.StreamMode.ON_DEMAND,
        )

        """AWS IotCore"""

        # Topic Rule Role
        topic_rule_name = "ArgosPermanentToKinesisRouter"
        topic_rule_role_name = f"{topic_rule_name}Role"
        topic_rule_role_policy_name = f"{topic_rule_name}Policy"

        topic_rule_role = iam.Role(
            self,
            id=topic_rule_role_name,
            role_name=topic_rule_role_name,
            assumed_by=iam.ServicePrincipal("iot.amazonaws.com"),
            inline_policies={
                topic_rule_role_policy_name: iam.PolicyDocument(
                    statements=[
                        create_policy_statement(
                            ["kinesis:PutRecord"],
                            kinesis_input_stream.stream_arn,
                            sid="WriteToKinesis",
                        )
                    ]
                ),
            },
        )

        # Topic Rule
        rule_sql = (
            f"SELECT encode(*, 'base64') AS payload, topic(3) as device_id, topic(5) as measurement_id "
            f"FROM 'argos/devices/+/up/+/'"
        )

        # noinspection PyUnusedLocal
        topic_rule = iot.CfnTopicRule(
            self,
            id=topic_rule_name,
            rule_name=topic_rule_name,
            topic_rule_payload=iot.CfnTopicRule.TopicRulePayloadProperty(
                sql=rule_sql,
                aws_iot_sql_version="2016-03-23",
                actions=[
                    iot.CfnTopicRule.ActionProperty(
                        kinesis=iot.CfnTopicRule.KinesisActionProperty(
                            role_arn=topic_rule_role.role_arn,
                            stream_name=kinesis_input_stream.stream_name,
                            partition_key="${topic(3)}",
                        ),
                    ),
                ],
            ),
        )

        """SQS"""
        sqs_input_queue = sqs.Queue(
            self,
            id="ArgosPermanentRawMessagesQueue.fifo",
            queue_name="ArgosPermanentRawMessagesQueue.fifo",
            content_based_deduplication=False,
            fifo=True,
            fifo_throughput_limit=sqs.FifoThroughputLimit.PER_MESSAGE_GROUP_ID,
            deduplication_scope=sqs.DeduplicationScope.MESSAGE_GROUP,
            max_message_size_bytes=262144,
            retention_period=Duration.days(4),
            # This should not break the order because when receive message is used once, the new messages behind the
            # read messages will not be discoverable unless the read messages are either deleted or become
            # visible again.
            # From AWS:
            # https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-visibility-timeout.html
            #   - When you receive a message with a message group ID, no more messages for the same message group ID
            #   are returned unless you delete the message or it becomes visible.
            visibility_timeout=Duration.minutes((15 * 6) + 5),
            removal_policy=RemovalPolicy.DESTROY,
        )

        """DynamoDB"""
        sorting_states_shelf = dynamo_db_table(
            scope=self,
            table_name="ArgosPermanentSortingStatesShelf",
            partition_key="measurement_id",
            sort_key="device_id",
            delete_protected=False,
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
        )
        counting_states_shelf = dynamo_db_table(
            scope=self,
            table_name="ArgosPermanentCountingStatesShelf",
            partition_key="measurement_id",
            sort_key="device_id",
            delete_protected=False,
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
        )
        discontinuous_events_shelf = dynamo_db_table(
            scope=self,
            table_name="ArgosPermanentDiscontinuousEventsShelf",
            partition_key="measurement_id",
            sort_key="event_hash",
            delete_protected=False,
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            ttl_attribute_name="_meta_ttl",
        )
        _kcl_consumer_table = dynamo_db_table(
            scope=self,
            table_name="ArgosKinesisOutputConsumerKCL",
            partition_key="leaseKey",
            sort_key=None,
            delete_protected=False,
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
        )

        """S3 Bucket"""

        raw_data_bucket_name = get_env_aware_string(
            "com.mytrafficdata2.{env}.argos-permanent"
        )
        raw_data_bucket_read_policy_name = f"{raw_data_bucket_name}-ReadPolicy"
        raw_data_bucket_write_policy_name = f"{raw_data_bucket_name}-WritePolicy"

        # noinspection PyTypeChecker
        raw_counting_data_s3_bucket = s3.Bucket(
            self,
            id=raw_data_bucket_name,
            bucket_name=raw_data_bucket_name,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
        )

        s3_read_statement = create_policy_statement(
            ["s3:GetObject", "s3:ListBucket"],
            raw_counting_data_s3_bucket.bucket_arn,
            raw_counting_data_s3_bucket.arn_for_objects("*"),
            sid="ReadAccessToCountingDataS3",
        )

        s3_read_managed_policy = iam.ManagedPolicy(
            self,
            id=raw_data_bucket_read_policy_name,
            managed_policy_name=raw_data_bucket_read_policy_name,
            description="Policy to only read data from raw counting data bucket",
            statements=[s3_read_statement],
        )
        write_ssm_param(
            self,
            self.stack_ssm_params.raw_data_bucket_read_policy_arn,
            s3_read_managed_policy.managed_policy_arn,
        )
        write_ssm_param(
            self,
            self.stack_ssm_params.raw_data_bucket_read_policy_name,
            s3_read_managed_policy.managed_policy_name,
        )

        s3_write_managed_policy = iam.ManagedPolicy(
            self,
            id=raw_data_bucket_write_policy_name,
            managed_policy_name=raw_data_bucket_write_policy_name,
            description="Policy to only read data from raw counting data bucket",
            statements=[
                create_policy_statement(
                    ["s3:GetObject", "s3:ListBucket", "s3:PutObject"],
                    raw_counting_data_s3_bucket.bucket_arn,
                    raw_counting_data_s3_bucket.arn_for_objects("*"),
                    sid="ReadWriteAccessToCountingDataS3",
                )
            ],
        )

        """MYTD2 ArgosKinesisConsumer Role"""
        argos_kcl_managed_policy = iam.ManagedPolicy(
            self,
            id="ArgosKinesisConsumerPolicy",
            managed_policy_name="ArgosKinesisConsumerPolicy",
            description="Policy for argos kinesis consumer to read/write dynamodb table, read kinesis stream, and "
            "read s3 buckets",
            statements=[
                s3_read_statement,
                create_policy_statement(
                    [
                        "dynamodb:CreateTable",
                        "dynamodb:DescribeTable",
                        "dynamodb:GetItem",
                        "dynamodb:PutItem",
                        "dynamodb:Scan",
                        "dynamodb:UpdateItem",
                        "dynamodb:DeleteItem",
                    ],
                    self.format_arn(
                        resource="table",
                        service="dynamodb",
                        resource_name="ArgosKinesisOutputConsumerKCL",
                    ),
                    sid="ReadWriteAccessToDynamoDB",
                ),
                create_policy_statement(
                    [
                        "kinesis:ListShards",
                        "kinesis:DescribeStream",
                        "kinesis:GetRecords",
                        "kinesis:GetShardIterator",
                    ],
                    kinesis_output_stream.stream_arn,
                    sid="ReadAccessToOutputKinesisStream",
                ),
                create_policy_statement(
                    ["cloudwatch:PutMetricData"],
                    "*",
                    sid="KclMonitoringPutMetricData",
                ),
            ],
        )
        write_ssm_param(
            self,
            parameter_name=self.stack_ssm_params.argos_kcl_managed_policy_arn,
            value=argos_kcl_managed_policy.managed_policy_arn,
        )
        write_ssm_param(
            self,
            parameter_name=self.stack_ssm_params.argos_kcl_managed_policy_name,
            value=argos_kcl_managed_policy.managed_policy_name,
        )

        """AWS Lambda"""

        lambda_code = get_lambda_code(
            directory=os.path.join(BASE_DIR, "assets/argos_permanent"),
            file="custom.Dockerfile",
            target="app",
            asset_name="mytrafficdata2/track-counting-lambda:latest",
        )
        lambda_env = get_lambda_env(
            sorting_states_shelf_table_name=sorting_states_shelf.table_name,
            counting_states_shelf_table_name=counting_states_shelf.table_name,
            discontinuous_events_shelf_table_name=discontinuous_events_shelf.table_name,
            kinesis_output_stream_stream_name=kinesis_output_stream.stream_name,
            raw_counting_data_s3_bucket_bucket_name=raw_counting_data_s3_bucket.bucket_name,
            raw_counting_data_s3_bucket_base="scheduled/",
            aws_account_region=aws_account_config.region,
            target_env=env_config.target_env,
            sqs_input_queue_queue_name=sqs_input_queue.queue_name,
            sqs_input_queue_queue_url=sqs_input_queue.queue_url,
            is_lambda_function="1",
        )

        # **Sorting Lambda
        lambda_logging_level = "INFO"
        sorting_function_name = "ArgosPermanentSortingFunction"
        sorting_function_role_name = f"{sorting_function_name}LambdaRole"
        sorting_function_policy_name = f"{sorting_function_name}LambdaPolicy"

        sorting_lambda_role = iam.Role(
            self,
            id=sorting_function_role_name,
            role_name=sorting_function_role_name,
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            managed_policies=[s3_write_managed_policy],
            inline_policies={
                sorting_function_policy_name: iam.PolicyDocument(
                    statements=[
                        lambda_logging_policy_statement(
                            stack=self, function_name=sorting_function_name
                        ),
                        create_policy_statement(
                            [
                                "kinesis:DescribeStream",
                                "kinesis:DescribeStreamConsumer",
                                "kinesis:DescribeStreamSummary",
                                "kinesis:GetRecords",
                                "kinesis:GetShardIterator",
                                "kinesis:ListShards",
                                "kinesis:ListStreams",
                                "kinesis:SubscribeToShard",
                            ],
                            kinesis_input_stream.stream_arn,
                            sid="ReadFromKinesis",
                        ),
                        create_policy_statement(
                            [
                                "sqs:SendMessage",
                                "sqs:GetQueueUrl",
                            ],
                            sqs_input_queue.queue_arn,
                            sid="SendMessagesToSQS",
                        ),
                        create_policy_statement(
                            [
                                "dynamodb:GetItem",
                                "dynamodb:BatchGetItem",
                                "dynamodb:PutItem",
                                "dynamodb:Query",
                                "dynamodb:BatchWriteItem",
                            ],
                            sorting_states_shelf.table_arn,
                            discontinuous_events_shelf.table_arn,
                            sid="AccessDynamoDB",
                        ),
                    ]
                ),
            },
        ).without_policy_updates()
        # ^ During the add_event_source call, a default policy is attached to lambda that allows it to access that
        # source. This is helpful but adds a confusing element. Let's keep things explicit and define those
        # policies ourselves.

        # noinspection PyTypeChecker
        sorting_lambda_function = _lambda.DockerImageFunction(
            self,
            id=sorting_function_name,
            function_name=sorting_function_name,
            code=lambda_code,
            environment={
                **lambda_env,
                "LAMBDA_LOGGING_LEVEL": lambda_logging_level,
            },
            role=sorting_lambda_role,
            memory_size=512,
            architecture=_lambda.Architecture.X86_64,
            timeout=Duration.minutes(15),
        )

        sorting_lambda_function.add_event_source(
            lambda_events.KinesisEventSource(
                stream=kinesis_input_stream,
                parallelization_factor=1,
                starting_position=_lambda.StartingPosition.TRIM_HORIZON,
                batch_size=70,
                enabled=True,
                max_batching_window=Duration.seconds(300),
                max_record_age=Duration.hours(168),
            )
        )

        # **Counting Lambda
        counting_function_name = "ArgosPermanentCountingFunction"
        counting_function_role_name = f"{counting_function_name}LambdaRole"
        counting_function_policy_name = f"{counting_function_name}LambdaPolicy"

        counting_lambda_role = iam.Role(
            self,
            id=counting_function_role_name,
            role_name=counting_function_role_name,
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            managed_policies=[s3_write_managed_policy],
            inline_policies={
                counting_function_policy_name: iam.PolicyDocument(
                    statements=[
                        lambda_logging_policy_statement(
                            stack=self, function_name=counting_function_name
                        ),
                        create_policy_statement(
                            [
                                "kinesis:PutRecord",
                                "kinesis:PutRecords",
                            ],
                            kinesis_output_stream.stream_arn,
                            sid="WriteToKinesis",
                        ),
                        create_policy_statement(
                            [
                                "sqs:ChangeMessageVisibility",
                                "sqs:DeleteMessage",
                                "sqs:GetQueueAttributes",
                                "sqs:GetQueueUrl",
                                "sqs:ReceiveMessage",
                            ],
                            sqs_input_queue.queue_arn,
                            sid="ReceiveMessagesFromSQS",
                        ),
                        create_policy_statement(
                            [
                                "dynamodb:GetItem",
                                "dynamodb:BatchGetItem",
                                "dynamodb:PutItem",
                                "dynamodb:Query",
                                "dynamodb:BatchWriteItem",
                            ],
                            counting_states_shelf.table_arn,
                            sid="AccessDynamoDB",
                        ),
                    ]
                ),
            },
        ).without_policy_updates()

        # noinspection PyTypeChecker
        counting_lambda_function = _lambda.DockerImageFunction(
            self,
            id=counting_function_name,
            function_name=counting_function_name,
            code=lambda_code,
            environment={
                **lambda_env,
                "LAMBDA_LOGGING_LEVEL": lambda_logging_level,
            },
            role=counting_lambda_role,
            memory_size=1800,
            architecture=_lambda.Architecture.X86_64,
            timeout=Duration.minutes(15),
        )

        counting_lambda_function.add_event_source(
            lambda_events.SqsEventSource(
                queue=sqs_input_queue, batch_size=10, enabled=True, max_concurrency=1000
            )
        )
        self._final_steps()
