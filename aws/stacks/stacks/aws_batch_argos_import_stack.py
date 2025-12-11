from aws_cdk import Annotations, Fn, RemovalPolicy
from aws_cdk import aws_batch as batch
from aws_cdk import aws_ec2 as ec2
from aws_cdk import aws_iam as iam
from aws_cdk import aws_ssm as ssm
from constructs import Construct
from stacks.base_stack import StackBase
from stacks.utils import cdk_config
from stacks.utils.batch import create_job_definition, get_container_env
from stacks.utils.common import create_policy_statement
from stacks.utils.ssm import write_ssm_param
from stacks.utils.ssm_parameters import AwsBatchArgosImportStackParams


class AwsBatchArgosImportStack(StackBase):
    stack_ssm_params: AwsBatchArgosImportStackParams = None

    def __init__(self, scope: Construct, construct_id: str, **kwargs):
        super().__init__(scope, construct_id, **kwargs)

        vpc_id = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_networking_stack.vpc_id
        )
        subnet_id_1 = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_networking_stack.vpc_subnet_id_1
        )
        subnet_id_2 = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_networking_stack.vpc_subnet_id_2
        )
        subnet_id_3 = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_networking_stack.vpc_subnet_id_3
        )

        app_runner_policy_name = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_app_stack.app_runner_policy_name
        )
        media_bucket_policy_name = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_app_stack.media_bucket_policy_name
        )
        ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_app_stack.repository_arn
        )
        app_repository_uri = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_app_stack.repository_uri
        )
        app_runner_policy = iam.ManagedPolicy.from_managed_policy_name(
            self, app_runner_policy_name, app_runner_policy_name
        )
        media_bucket_policy = iam.ManagedPolicy.from_managed_policy_name(
            self, media_bucket_policy_name, media_bucket_policy_name
        )

        vpc = ec2.Vpc.from_vpc_attributes(
            self,
            id="VPC",
            vpc_id=vpc_id,
            availability_zones=Fn.get_azs(),
            public_subnet_ids=[subnet_id_1, subnet_id_2, subnet_id_3],
        )

        # Acknowledge that we don't have correct azs and route tables ids
        Annotations.of(vpc).acknowledge_warning(
            "@aws-cdk/aws-ec2:vpcAttributeIsListTokenavailabilityZones"
        )
        Annotations.of(vpc).acknowledge_warning("@aws-cdk/aws-ec2:noSubnetRouteTableId")

        fargate_compute_env = batch.FargateComputeEnvironment(
            self,
            id="ArgosImportAndCountComputeEnv",
            compute_environment_name="ArgosImportAndCountComputeEnv",
            vpc_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PUBLIC),
            vpc=vpc,
            maxv_cpus=1024,
        )
        fargate_compute_env.apply_removal_policy(RemovalPolicy.DESTROY)

        job_queue = batch.JobQueue(
            self,
            id="ArgosImportAndCountJobQueue",
            job_queue_name="ArgosImportAndCountJobQueue",
            compute_environments=[
                batch.OrderedComputeEnvironment(
                    compute_environment=fargate_compute_env, order=1
                )
            ],
            priority=10,
        )
        job_queue.apply_removal_policy(RemovalPolicy.DESTROY)

        task_execution_role_name = "TaskExecutionRole"
        task_execution_role = iam.Role(
            self,
            id=task_execution_role_name,
            role_name=task_execution_role_name,
            assumed_by=iam.ServicePrincipal("ecs-tasks.amazonaws.com"),
            managed_policies=[app_runner_policy],
        )

        job_role_name = "JobRole"
        job_role = iam.Role(
            self,
            id=job_role_name,
            role_name=job_role_name,
            assumed_by=iam.ServicePrincipal("ecs-tasks.amazonaws.com"),
            managed_policies=[
                app_runner_policy,
                media_bucket_policy,
            ],
        )

        base_import_command = [
            "python",
            "manage.py",
            "importargosmeasurementfilefromtusd",
            "Ref::tusd_file",
            "--user-id",
            "Ref::user_id",
            "--measuring-site-id",
            "Ref::measuring_site_id",
            "--device-id",
            "Ref::device_id",
            "--import-tracks",
            "Ref::import_tracks",
        ]
        argos_import_job_definitions = {
            "Import": {"command": base_import_command},
            "SplitImport": {
                "command": base_import_command
                + [
                    "--timelines-json-dict",
                    "Ref::timelines_json_dict",
                ],
            },
            "MergeImport": {
                "command": base_import_command
                + [
                    "--merge-with",
                    "Ref::merge_with_tusd_file",
                ]
            },
            "Update": {
                "command": [
                    "python",
                    "manage.py",
                    "updateargosmeasurement",
                    "Ref::measurement_id",
                    "--user-id",
                    "Ref::user_id",
                    "--force-old-counting",
                    "Ref::force_old_counting",
                ]
            },
        }
        container_env = get_container_env(cdk_config.env_config.target_env_full_name)
        job_def_names = []
        for job_type, job_definition in argos_import_job_definitions.items():
            job_def = create_job_definition(
                self,
                job_name=job_type,
                command=job_definition["command"],
                container_env=container_env,
                task_execution_role=task_execution_role,
                job_role=job_role,
                app_repository_uri=app_repository_uri,
            )
            job_def_names.append(job_def.job_definition_name)

        # Create a policy that can be used to access the resources of this stack
        argos_import_stack_usage_policy = iam.ManagedPolicy(
            self,
            id="AwsBatchArgosImportStackPolicy",
            managed_policy_name="AwsBatchArgosImportStackPolicy",
            statements=[
                create_policy_statement(
                    ["batch:SubmitJob", "batch:TerminateJob"],
                    *[
                        self.format_arn(
                            service="batch",
                            resource="job-definition",
                            resource_name=job_def_name,
                        )
                        for job_def_name in job_def_names
                    ],
                    sid="AccessJobActions",
                ),
                create_policy_statement(
                    ["batch:SubmitJob"],
                    job_queue.job_queue_arn,
                    sid="AllowJobSubmitToQueue",
                ),
                create_policy_statement(
                    ["batch:TerminateJob"],
                    self.format_arn(service="batch", resource="job", resource_name="*"),
                    sid="AllowJobsToTerminate",
                ),
            ],
        )

        write_ssm_param(
            self,
            parameter_name=self.stack_ssm_params.argos_import_jobs_policy_name,
            value=argos_import_stack_usage_policy.managed_policy_name,
            description="ARN of the AwsBatchArgosImportStackPolicy",
        )
