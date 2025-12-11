import typing
from aws_cdk import (
    Stack,
    Duration,
    Size,
    RemovalPolicy,
    aws_iam as iam,
    aws_logs as logs,
    aws_batch as batch,
    aws_ecs as ecs,
)

from stacks.utils.common import camel_to_kebab


def get_container_env(app_env: str) -> typing.Mapping:
    return {"SERVICE_ID": "batch", "ENVIRONMENT": app_env}


def create_job_definition(
    stack: Stack,
    job_name: str,
    command: typing.List,
    container_env: typing.Mapping,
    task_execution_role: iam.Role,
    job_role: iam.Role,
    app_repository_uri: str,
):
    job_definition_name = f"Argos{job_name}JobDef"
    log_group = logs.LogGroup(
        stack,
        id=f"{job_definition_name}LogGroup",
        log_group_name=f"/aws/batch/job/{camel_to_kebab(job_name)}",
        retention=logs.RetentionDays.THREE_MONTHS,
        removal_policy=RemovalPolicy.DESTROY,
    )
    job_def = batch.EcsJobDefinition(
        stack,
        job_definition_name,
        job_definition_name=job_definition_name,
        container=batch.EcsFargateContainerDefinition(
            stack,
            id=f"Argos{job_name}JobContainer",
            image=ecs.ContainerImage.from_registry(app_repository_uri),
            command=command,
            environment=container_env,
            memory=Size.mebibytes(4096),
            cpu=1,
            execution_role=task_execution_role,
            job_role=job_role,
            logging=ecs.LogDriver.aws_logs(
                stream_prefix=f"argos-{camel_to_kebab(job_name)}-job",
                log_group=log_group,
            ),
            # Needed for ECR, Secrets Manager access.
            # Is there a better option?
            # Reference:
            # https://stackoverflow.com/questions/61265108/aws-ecs-fargate-resourceinitializationerror-unable-to-pull-secrets-or-registry
            assign_public_ip=True,
        ),
        timeout=Duration.hours(24),
    )
    job_def.apply_removal_policy(RemovalPolicy.DESTROY)
    return job_def
