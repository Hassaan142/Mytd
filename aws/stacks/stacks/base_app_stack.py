from aws_cdk import (
    ArnFormat,
    RemovalPolicy,
    aws_ecr as ecr,
    aws_iam as iam,
    aws_s3 as s3,
)
from constructs import Construct

from stacks.base_stack import StackBase
from stacks.utils.cdk_config import get_env_aware_string
from stacks.utils.common import create_policy_statement
from stacks.utils.ssm import write_ssm_param
from stacks.utils.ssm_parameters import (
    BaseAppStackParams,
)


class BaseAppStack(StackBase):
    stack_ssm_params: BaseAppStackParams = None

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        """ECR Repository"""
        ecr_repository_name = "mytrafficdata2/app"
        ecr_repository_policy_name = "MyTrafficData2AppPolicy"
        repository = ecr.Repository(
            self,
            id=ecr_repository_name,
            repository_name=ecr_repository_name,
            empty_on_delete=True,
            image_tag_mutability=ecr.TagMutability.MUTABLE,
            removal_policy=RemovalPolicy.DESTROY,
        )

        # TODO We may not need this at all actually
        ecr_policy = iam.ManagedPolicy(
            self,
            id=ecr_repository_policy_name,
            managed_policy_name=ecr_repository_policy_name,
            statements=[
                create_policy_statement(
                    ["ecr:CreateRepository"], repository.repository_arn
                )
            ],
        )

        """S3"""
        # TODO: Better bucket removal policy in case of production deployment
        main_bucket_name = get_env_aware_string("com.mytrafficdata2.{env}")
        # noinspection PyTypeChecker
        s3.Bucket(
            self,
            id=main_bucket_name,
            bucket_name=main_bucket_name,
            object_ownership=s3.ObjectOwnership.OBJECT_WRITER,
            versioned=False,
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            access_control=s3.BucketAccessControl.BUCKET_OWNER_FULL_CONTROL,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
        )

        deploy_bucket_name = get_env_aware_string("com.mytrafficdata2.{env}.deploy")
        deploy_bucket_policy_name = f"{deploy_bucket_name}-Policy"
        deploy_bucket = s3.Bucket(
            self,
            id=deploy_bucket_name,
            bucket_name=deploy_bucket_name,
            object_ownership=s3.ObjectOwnership.OBJECT_WRITER,
            versioned=False,
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            access_control=s3.BucketAccessControl.BUCKET_OWNER_FULL_CONTROL,
            block_public_access=s3.BlockPublicAccess(
                block_public_policy=True, restrict_public_buckets=True
            ),
        )

        # For code deploy as well as EC2
        deploy_bucket_policy = iam.ManagedPolicy(
            self,
            id=deploy_bucket_policy_name,
            managed_policy_name=deploy_bucket_policy_name,
            statements=[
                create_policy_statement(
                    [
                        "s3:ListAllMyBuckets",
                        "s3:HeadBucket",
                        "s3:ListBucket",
                        "s3:GetObject",
                    ],
                    deploy_bucket.bucket_arn,
                    deploy_bucket.arn_for_objects("*"),
                )
            ],
        )

        # TODO: Check custom domain settings in production to reproduce them in dev

        media_bucket_name = get_env_aware_string("com.mytrafficdata2.{env}.media")
        media_bucket_policy_name = f"{media_bucket_name}-Policy"
        # noinspection PyTypeChecker
        media_bucket = s3.Bucket(
            self,
            id=media_bucket_name,
            bucket_name=media_bucket_name,
            versioned=False,
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            object_ownership=s3.ObjectOwnership.OBJECT_WRITER,
            block_public_access=s3.BlockPublicAccess(
                block_public_acls=False,
                block_public_policy=True,
                ignore_public_acls=False,
                restrict_public_buckets=True,
            ),
            cors=[
                s3.CorsRule(
                    allowed_headers=["Authorization", "Content-Type"],
                    allowed_methods=[s3.HttpMethods.GET, s3.HttpMethods.HEAD],
                    allowed_origins=["*"],
                    exposed_headers=["Access-Control-Allow-Origin"],
                    max_age=60,
                )
            ],
        )
        media_bucket_policy = iam.ManagedPolicy(
            self,
            id=media_bucket_policy_name,
            managed_policy_name=media_bucket_policy_name,
            statements=[
                create_policy_statement(
                    [
                        "s3:DeleteObject*",
                        "s3:GetBucket*",
                        "s3:List*",
                        "s3:PutObject",
                        "s3:PutObjectAcl",
                        "s3:ListBucket",
                        "s3:GetObject",
                        "s3:GetObjectAcl",
                        "s3:DeleteObject",
                    ],
                    media_bucket.bucket_arn,
                    media_bucket.arn_for_objects("*"),
                )
            ],
        )

        static_bucket_name = get_env_aware_string("com.mytrafficdata2.{env}.static")
        static_bucket_policy_name = f"{static_bucket_name}-Policy"

        # TODO: See how static is served from static.mytrafficdata2.com since it's not present in the test stack for
        #  some reason
        static_bucket = s3.Bucket(
            self,
            id=static_bucket_name,
            bucket_name=static_bucket_name,
            versioned=False,
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            object_ownership=s3.ObjectOwnership.OBJECT_WRITER,
            block_public_access=s3.BlockPublicAccess(
                block_public_acls=False,
                block_public_policy=True,
                ignore_public_acls=False,
                restrict_public_buckets=True,
            ),
        )

        static_bucket_policy = iam.ManagedPolicy(
            self,
            id=static_bucket_policy_name,
            managed_policy_name=static_bucket_policy_name,
            statements=[
                create_policy_statement(
                    [
                        "s3:DeleteObject*",
                        "s3:GetBucket*",
                        "s3:List*",
                        "s3:PutObject",
                        "s3:PutObjectAcl",
                        "s3:ListBucket",
                        "s3:GetObject",
                        "s3:GetObjectAcl",
                        "s3:DeleteObject",
                    ],
                    static_bucket.bucket_arn,
                    static_bucket.arn_for_objects("*"),
                )
            ],
        )

        """Base Application Runner Policy"""
        app_runner_policy_name = "Mytd2ApplicationRunnerPolicy"
        app_runner_policy = iam.ManagedPolicy(
            self,
            id="BaseApplicationRunnerPolicy",
            managed_policy_name=app_runner_policy_name,
            document=iam.PolicyDocument(
                statements=[
                    create_policy_statement(
                        [
                            "ecr:BatchCheckLayerAvailability",
                            "ecr:GetDownloadUrlForLayer",
                            "ecr:GetRepositoryPolicy",
                            "ecr:DescribeRepositories",
                            "ecr:ListImages",
                            "ecr:DescribeImages",
                            "ecr:BatchGetImage",
                        ],
                        repository.repository_arn,
                        sid="AllowReadingAppRepository",
                    ),
                    create_policy_statement(
                        ["ecr:GetAuthorizationToken"],
                        "*",
                        sid="AllowECRAuthentication",
                    ),
                    create_policy_statement(
                        [
                            "secretsmanager:GetSecretValue",
                            "secretsmanager:CreateSecret",
                            "secretsmanager:PutSecretValue",
                        ],
                        self.format_arn(
                            region="*",
                            account="*",
                            service="secretsmanager",
                            resource="secret",
                            resource_name="mytd2/*",
                            arn_format=ArnFormat.COLON_RESOURCE_NAME,
                        ),
                        sid="AllowAccessToSecrets",
                    ),
                    create_policy_statement(
                        ["codedeploy:RegisterApplicationRevision"],
                        "*",
                        sid="AllowRegisterApplicationRevision",
                    ),
                ]
            ),
        )

        write_ssm_param(
            scope=self,
            parameter_name=self.stack_ssm_params.repository_arn,
            value=repository.repository_arn,
        )
        write_ssm_param(
            scope=self,
            parameter_name=self.stack_ssm_params.repository_uri,
            value=repository.repository_uri,
        )
        write_ssm_param(
            scope=self,
            parameter_name=self.stack_ssm_params.repository_policy_name,
            value=ecr_policy.managed_policy_name,
        )
        write_ssm_param(
            scope=self,
            parameter_name=self.stack_ssm_params.deploy_bucket_policy_arn,
            value=deploy_bucket_policy.managed_policy_arn,
        )
        write_ssm_param(
            scope=self,
            parameter_name=self.stack_ssm_params.deploy_bucket_policy_name,
            value=deploy_bucket_policy.managed_policy_name,
        )
        write_ssm_param(
            scope=self,
            parameter_name=self.stack_ssm_params.media_bucket_policy_arn,
            value=media_bucket_policy.managed_policy_arn,
        )
        write_ssm_param(
            scope=self,
            parameter_name=self.stack_ssm_params.media_bucket_policy_name,
            value=media_bucket_policy.managed_policy_name,
        )
        write_ssm_param(
            scope=self,
            parameter_name=self.stack_ssm_params.static_bucket_policy_arn,
            value=static_bucket_policy.managed_policy_arn,
        )
        write_ssm_param(
            scope=self,
            parameter_name=self.stack_ssm_params.static_bucket_policy_name,
            value=static_bucket_policy.managed_policy_name,
        )
        write_ssm_param(
            scope=self,
            parameter_name=self.stack_ssm_params.app_runner_policy_name,
            value=app_runner_policy.managed_policy_name,
        )

        self._final_steps()
