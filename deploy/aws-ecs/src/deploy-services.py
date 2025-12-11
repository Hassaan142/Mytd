#!/usr/bin/env python
# -*- coding: utf-8 -*-
import argparse
import datetime
import json
import logging
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from enum import Enum
from functools import partial
from hashlib import sha256
from json import JSONDecodeError
from pprint import pformat
from string import Template

import boto3
import botocore.exceptions
import dictdiffer
import typing
import ntplib

from botocore.exceptions import ClientError

logger = logging.getLogger("deploy")


def request_time_from_ntp():
    return ntplib.NTPClient().request("pool.ntp.org").tx_time


def _argparse_map_type(map_str):
    try:
        return dict(
            map(str.strip, token.split("="))
            for token in map_str.replace(";", ",").split(",")
        )
    except ValueError:
        raise argparse.ArgumentTypeError("Please use format: KEY1=VAL1,KEY2=VAL2,...")


ERROR_CLUSTER_NOT_PROVIDED = 101
ERROR_CODE_DEPLOY_NOT_PROVIDED = 102
ERROR_TASK_DEFINITION_FILE_NOT_FOUND = 103
ERROR_READING_TASK_DEFINITION_FILE_FAILED = 104
ERROR_PARSING_TASK_DEFINITION_FILE_FAILED = 105
ERROR_CREATE_LOAD_BALANCER_ARGUMENTS_MISSING = 106
ERROR_CREATE_LOAD_BALANCER_TARGET_GROUP_ARGUMENTS_MISSING = 107
ERROR_CREATE_SERVICE_SECURITY_GROUP_ARGUMENTS_MISSING = 108
ERROR_CREATE_SERVICE_ARGUMENTS_MISSING = 109
ERROR_CREATE_LOAD_BALANCER_HTTPS_LISTENER_ARGUMENTS_MISSING = 110
ERROR_CREATE_LOAD_BALANCER_HTTPS_LISTENER_CERTIFICATE_NOT_FOUND = 111
ERROR_DATABASE_SECURITY_GROUP_ID_DOES_NOT_EXIST = 112
ERROR_SERVICE_DOES_NOT_EXIST = 113
ERROR_SECRET_DOES_NOT_EXIST = 114

ERROR_BOTO_CLIENT_EXCEPTION = 200


DEFAULT_TASK_DEFS_DIR_PATH = "task-defs"
DEFAULT_DATAPASE_PORT = 5432


class IpProtocol(str, Enum):
    TCP = "TCP"
    UDP = "UDP"


@dataclass
class Ec2IpPermission:
    protocol: IpProtocol
    from_port: int
    to_port: int
    cidr_ips: typing.Iterable[str]


class EcsDeployException(Exception):
    """Base exception for this module"""

    def __init__(self, error_code, *args, **kwargs):
        self.error_code = error_code
        super().__init__(*args, **kwargs)


def get_pprint_seq(seq):
    return ", ".join(f"`{elem}`" for elem in seq)


class EnvValidationError(Exception):
    pass

def _validate_env_choices(val, choices):
    valid = False
    for option in choices:
        if option == val:
            valid = True
            break

    if not valid:
        raise EnvValidationError(f"`{val}` is not a valid choice. Valid choices: {choices}")

def get_environ_string(var, default=None, choices=None):
    val = os.environ.get(var, None)
    if not val:
        return default
    if choices:
        _validate_env_choices(val, choices)
    return val


def get_environ_bool(key, default=None, choices=None):
    value = os.environ.get(key, None)
    if value is None or value == "":
        return default
    if value.isdigit():
        return bool(int(value))
    return value.lower() == "true"


def get_environ_array(var, default=None, choices=None):
    val = os.environ.get(var, None)
    if val is None:
        return default or []
    vals = val.split(",")
    if choices:
        for val in vals:
            _validate_env_choices(val, choices)
    return vals


def get_environ_map(var, default=None, choices=None):
    val = os.environ.get(var, None)
    if val is None:
        return default or {}
    return _argparse_map_type(var)


def get_boto_session(
    access_key_id=None,
    secret_access_key=None,
    region=None,
    profile=None,
    session_token=None,
):
    return boto3.Session(
        aws_access_key_id=access_key_id,
        aws_secret_access_key=secret_access_key,
        aws_session_token=session_token,
        region_name=region,
        profile_name=profile,
    )


def get_boto_session_from_args(args):
    return get_boto_session(
        access_key_id=args.aws_access_key_id,
        secret_access_key=args.aws_secret_access_key,
        session_token=args.aws_session_token,
        region=args.region_name,
        profile=args.profile_name,
    )


def get_secret_or_raise(secrets_manager_client, secrets_prefix, secret_name):
    secrete_name_full = os.path.join(secrets_prefix, secret_name)
    logger.debug(f"Loading secret {secrete_name_full}.")
    secret = secrets_manager_client.get_secret(secrete_name_full)
    if secret is None:
        raise EcsDeployException(
            ERROR_SECRET_DOES_NOT_EXIST, f"Secret `{secrete_name_full}` is missing."
        )
    return secret["ARN"]


def get_secrets_from_task_def_template(
    secrets_manager_client, secrets_prefix, task_def_tmpl
):
    template_vars = [v[2] or v[3] for v in Template.pattern.findall(task_def_tmpl)]
    return {
        v: get_secret_or_raise(
            secrets_manager_client,
            secrets_prefix,
            v.lstrip("__SECRET_").replace("_", "-").lower(),
        )
        for v in template_vars
        if v.startswith("__SECRET_")
    }


def load_local_task_defs(
    name,
    task_defs_path,
    service_id,
    environment,
    ecs_task_execution_role_arn,
    secrets_manager_client,
    secrets_prefix,
):
    task_def_path = os.path.join(task_defs_path, name) + ".json"
    try:
        with open(task_def_path) as task_def_f:
            task_def_tmpl = task_def_f.read()
    except FileNotFoundError:
        raise EcsDeployException(
            ERROR_TASK_DEFINITION_FILE_NOT_FOUND,
            f"Task definition file for `{name}` not found (Tried path `{task_def_path}`).",
        )
    except (IOError, OSError) as exc:
        raise EcsDeployException(
            ERROR_READING_TASK_DEFINITION_FILE_FAILED,
            f"Error opening task definition file `{task_def_path}`: {exc}.",
        )

    task_def_env = json.dumps(
        [
            {"name": "SERVICE_ID", "value": service_id},
            {"name": "ENVIRONMENT", "value": environment},
        ]
    )[1:-1]

    secret_substitutes = get_secrets_from_task_def_template(
        secrets_manager_client, secrets_prefix, task_def_tmpl
    )

    # substitute dynamic content
    task_def_json = Template(task_def_tmpl).substitute(
        service_id=service_id,
        ecs_task_execution_role_arn=ecs_task_execution_role_arn,
        environment=task_def_env,
        **secret_substitutes,
    )

    try:
        task_def = json.loads(task_def_json)
    except JSONDecodeError as exc:
        raise EcsDeployException(
            ERROR_PARSING_TASK_DEFINITION_FILE_FAILED,
            f"Could not parse task definition file `{task_def_path}`: {exc}.",
        )

    return task_def


def sync_config_s3_mount_and_inject_task_def(
    task_def, bucket_name, service_name, path_map, dry_run=False
):
    sider_car_def = {
        "mountPoints": [],
        "image": "amazon/aws-cli:2.4.29",
        "essential": False,
        "name": "fetch-config-at-startup",
    }
    commands = []
    mount_points = []
    for i, (local_path, container_path) in enumerate(path_map.items()):
        conf_id = f"conf{i}"
        s3_bucket_path = os.path.join(
            *[s.encode() for s in [f"s3://{bucket_name}", service_name, conf_id]]
        )

        logger.info(
            f"Sync local configuration at {local_path} with bucket {bucket_name}"
        )
        S3Client.sync_bucket(s3_bucket_path, local_path, dry_run)

        sider_car_def["mountPoints"].append(
            {"containerPath": container_path, "sourceVolume": conf_id}
        )

        commands.append(f"aws s3 sync {s3_bucket_path.decode()} {container_path}")
        mount_points.append((container_path, conf_id))

    sider_car_def["entryPoint"] = ["sh"]
    sider_car_def["command"] = ["-c", " && ".join(commands)]

    task_def["containerDefinitions"].insert(0, sider_car_def)

    for i, (container_path, conf_id) in enumerate(mount_points):
        if "dependsOn" not in task_def["containerDefinitions"][1 + i]:
            task_def["containerDefinitions"][1 + i]["dependsOn"] = []
        task_def["containerDefinitions"][1 + i]["dependsOn"].append(
            {"containerName": "fetch-config-at-startup", "condition": "SUCCESS"}
        )

        if "mountPoints" not in task_def["containerDefinitions"][1 + i]:
            task_def["containerDefinitions"][1 + i]["mountPoints"] = []
        if "volumes" not in task_def:
            task_def["volumes"] = []

        task_def["containerDefinitions"][1 + i]["mountPoints"].append(
            {"containerPath": container_path, "sourceVolume": conf_id}
        )
        task_def["volumes"].append(
            {
                "name": conf_id,
            }
        )


class EcsClusterDeployClient:
    def __init__(self, session, cluster_name):
        self.client = session.client("ecs")
        self.cluster_name = cluster_name

    def get_cluster(self):
        clusters = self.client.describe_clusters(clusters=[self.cluster_name])[
            "clusters"
        ]
        if not clusters:
            return None
        return clusters[0]

    def create_cluster(self):
        return self.client.create_cluster(clusterName=self.cluster_name)["cluster"]

    def get_task_definition(self, task_def_family):
        try:
            return self.client.describe_task_definition(taskDefinition=task_def_family)[
                "taskDefinition"
            ]
        except ClientError as exc:
            if (
                exc.response["Error"]["Message"]
                == "Unable to describe task definition."
            ):
                return {}
            raise exc

    def create_or_update_task_def(self, task_def):
        return self.client.register_task_definition(**task_def)["taskDefinition"]

    def run_task(
        self,
        task_definition,
        subnet,
        security_group,
        launch_type="FARGATE",
        public_ip=False,
    ):
        return self.client.run_task(
            cluster=self.cluster_name,
            taskDefinition=task_definition,
            launchType=launch_type,
            networkConfiguration={
                "awsvpcConfiguration": {
                    "subnets": [
                        subnet,
                    ],
                    "securityGroups": [
                        security_group,
                    ],
                    "assignPublicIp": "ENABLED" if public_ip else "DISABLED",
                }
            },
        )["tasks"][0]

    def update_service(self, service, task_definition, force_new_deployment=False):
        self.client.update_service(
            cluster=self.cluster_name,
            service=service,
            taskDefinition=task_definition,
            forceNewDeployment=force_new_deployment,
        )

    def get_service(self, name):
        services = self.client.describe_services(
            cluster=self.cluster_name, services=[name]
        )["services"]
        if services and services[0]["status"] != "INACTIVE":
            return services[0]
        return None

    def create_service(
        self,
        name,
        container_def,
        family,
        subnet,
        security_group,
        service_discovery_arn,
        load_balancer_target_group_arn=None,
        deployment_controller="ECS",
    ):

        load_balancers = []
        if load_balancer_target_group_arn:
            load_balancers.append(
                {
                    "targetGroupArn": load_balancer_target_group_arn,
                    "containerName": container_def["name"],
                    "containerPort": container_def["portMappings"][0]["containerPort"],
                },
            )

        return self.client.create_service(
            cluster=self.cluster_name,
            serviceName=name,
            taskDefinition=family,
            loadBalancers=load_balancers,
            launchType="FARGATE",
            schedulingStrategy="REPLICA",
            deploymentController={"type": deployment_controller or "ECS"},
            platformVersion="LATEST",
            networkConfiguration={
                "awsvpcConfiguration": {
                    "assignPublicIp": "DISABLED",
                    "securityGroups": [security_group.id],
                    "subnets": [subnet],
                }
            },
            serviceRegistries=[{"registryArn": service_discovery_arn}],
            desiredCount=1,
        )["service"]

    def wait_until_task_is_running(self, task_name, delay=5, max_attempts=30):
        waiter = self.client.get_waiter("tasks_running")
        waiter.wait(
            cluster=self.cluster_name,
            tasks=[task_name],
            WaiterConfig={"Delay": delay, "MaxAttempts": max_attempts},
        )


class S3Client:
    def __init__(self, session):
        self.resource = session.resource("s3")
        self.client = session.client("s3")

    def create_bucket(self, bucket_name):
        self.resource.create_bucket(
            Bucket=bucket_name,
            CreateBucketConfiguration={
                "LocationConstraint": os.getenv("AWS_DEFAULT_REGION")
            },
        )

    def create_private_bucket(self, bucket_name):
        self.create_bucket(bucket_name)
        self.client.put_public_access_block(
            Bucket=bucket_name,
            PublicAccessBlockConfiguration={
                "BlockPublicAcls": True,
                "IgnorePublicAcls": True,
                "BlockPublicPolicy": True,
                "RestrictPublicBuckets": True,
            },
        )

    def bucket_exists(self, bucket_name):
        return self.resource.Bucket(bucket_name) in self.resource.buckets.all()

    @staticmethod
    def sync_bucket(bucket_path, local_path, dry_run=False):
        args = [
            "aws",
            "s3",
            "sync",
            local_path,
            bucket_path,
        ]
        if dry_run:
            args.append("--dryrun")
        result = subprocess.run(args, capture_output=True)
        result.check_returncode()


class ServiceDiscoveryClient:
    def __init__(self, session):
        self.client = session.client("servicediscovery")

    def get_namespace_by_id(self, namespace_id):
        try:
            return self.client.get_namespace(Id=namespace_id)["Namespace"]
        except botocore.exceptions.ClientError as error:
            if error.response["Error"]["Code"] == "NamespaceNotFound":
                return
            raise error

    def get_namespace(self, name):
        response = self.client.list_namespaces()
        for namespace in response["Namespaces"]:
            if namespace["Name"] == name:
                return namespace
        return None

    def create_private_namespace(self, name, vpc_id):
        response = self.client.create_private_dns_namespace(Name=name, Vpc=vpc_id)
        operation = self.client.get_operation(OperationId=response["OperationId"])
        return self.get_namespace_by_id(operation["Operation"]["Targets"]["NAMESPACE"])

    def create_service(
        self,
        name,
        namespace,
        dns_type="A",
        dns_ttl=300,
        health_check_failure_threshold=1,
    ):
        return self.client.create_service(
            Name=name,
            DnsConfig={
                "NamespaceId": namespace["Id"],
                "DnsRecords": [{"Type": dns_type, "TTL": dns_ttl}],
            },
            HealthCheckCustomConfig={
                "FailureThreshold": health_check_failure_threshold
            },
        )["Service"]

    def get_service(self, name):
        response = self.client.list_services()
        for service in response["Services"]:
            if service["Name"] == name:
                return service
        return None


class CodeDeployClient:
    def __init__(self, session, app_name):
        self.client = session.client("codedeploy")
        self.app_name = app_name

    def create_application(self):
        return self.client.create_application(
            applicationName=self.app_name,
            computePlatform="ECS",
        )["applicationId"]

    def get_application(self):
        return self.client.get_application(applicationName=self.app_name)[
            "application"
        ]["applicationId"]

    def deploy_group(self, deployment_group_name, revision_str):
        self.client.create_deployment(
            applicationName=self.app_name,
            deploymentGroupName=deployment_group_name,
            revision={
                "revisionType": "AppSpecContent",
                "appSpecContent": {
                    "content": revision_str,
                    "sha256": sha256(revision_str.encode()).hexdigest(),
                },
            },
        )

    def create_deployment_group(
        self,
        name,
        target_group_1_name,
        target_group_2_name,
        listener_arn,
        service_role_arn,
        service_name,
        cluster_name,
    ):
        return self.client.create_deployment_group(
            applicationName=self.app_name,
            deploymentGroupName=name,
            autoRollbackConfiguration={
                "enabled": True,
                "events": ["DEPLOYMENT_FAILURE"],
            },
            blueGreenDeploymentConfiguration={
                "deploymentReadyOption": {
                    "actionOnTimeout": "CONTINUE_DEPLOYMENT",
                    "waitTimeInMinutes": 0,
                },
                "terminateBlueInstancesOnDeploymentSuccess": {
                    "action": "TERMINATE",
                    "terminationWaitTimeInMinutes": 5,
                },
            },
            deploymentStyle={
                "deploymentOption": "WITH_TRAFFIC_CONTROL",
                "deploymentType": "BLUE_GREEN",
            },
            loadBalancerInfo={
                "targetGroupPairInfoList": [
                    {
                        "targetGroups": [
                            {"name": target_group_1_name},
                            {"name": target_group_2_name},
                        ],
                        "prodTrafficRoute": {"listenerArns": [listener_arn]},
                    },
                ],
            },
            serviceRoleArn=service_role_arn,
            ecsServices=[{"serviceName": service_name, "clusterName": cluster_name}],
        )["deploymentGroupId"]

    def get_deployment_group(self, deployment_group_name):
        try:
            return self.client.get_deployment_group(
                applicationName=self.app_name, deploymentGroupName=deployment_group_name
            )["deploymentGroupInfo"]
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "DeploymentGroupDoesNotExistException":
                return None
            raise exc


class ELBv2Client:
    def __init__(self, session, load_balancer_name):
        self.client = session.client("elbv2")
        self.load_balancer_name = load_balancer_name

    def get_load_balancer(self):
        try:
            return self.client.describe_load_balancers(Names=[self.load_balancer_name])[
                "LoadBalancers"
            ][0]
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "LoadBalancerNotFound":
                return None
            raise exc

    def create_load_balancer(self, subnets, security_group, idle_timeout=None):
        load_balancer = self.client.create_load_balancer(
            Name=self.load_balancer_name,
            Subnets=subnets,
            SecurityGroups=[security_group.id],
        )["LoadBalancers"][0]
        if idle_timeout:
            self.client.modify_load_balancer_attributes(
                LoadBalancerName=self.load_balancer_name,
                LoadBalancerAttributes={
                    "ConnectionSettings": {"IdleTimeout": idle_timeout}
                },
            )
        return load_balancer

    def get_target_group(self, name):
        try:
            return self.client.describe_target_groups(Names=[name])["TargetGroups"][0]
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "TargetGroupNotFound":
                return None
            raise exc

    def create_target_group(self, name, vpc_id):
        return self.client.create_target_group(
            Name=name,
            Protocol="HTTP",
            # port does not matter here since it will be overridden by AWS
            # when a new target is registered (which is each time when a task is deployed)
            Port=80,
            VpcId=vpc_id,
            TargetType="ip",
            HealthCheckProtocol="HTTP",
            HealthCheckPath="/health",
        )["TargetGroups"][0]

    def get_https_listener(self, load_balancer_arn):
        listener = [
            listener
            for listener in self.client.describe_listeners(
                LoadBalancerArn=load_balancer_arn,
            )["Listeners"]
            if listener["Port"] == 443 and listener["Protocol"] == "HTTPS"
        ]
        if listener:
            return listener[0]
        return None

    def create_https_listener(
        self, load_balancer_arn, target_group_arn, certificate_arn
    ):
        return self.client.create_listener(
            LoadBalancerArn=load_balancer_arn,
            Protocol="HTTPS",
            Port=443,
            DefaultActions={
                "Type": "forward",
                "TargetGroupArn": target_group_arn,
            },
            Certificates=[{"CertificateArn": certificate_arn}],
        )["Listeners"][0]

    def get_rules(self, listener_arn):
        return self.client.describe_rules(ListenerArn=listener_arn)["Rules"]

    def get_rule_for_host_header(self, listener_arn, host_header):
        rules = self.get_rules(listener_arn)
        for rule in rules:
            for condition in rule["Conditions"]:
                if host_header in condition["HostHeaderConfig"]["Values"]:
                    return rule
        return None

    def create_host_header_rule(
        self, listener_arn, host_header, target_group_arn, priority
    ):
        return self.client.create_rule(
            ListenerArn=listener_arn,
            Conditions=[
                {
                    "Field": "host-header",
                    "Values": [host_header],
                }
            ],
            Actions=[{"Type": "forward", "TargetGroupArn": target_group_arn}],
            Priority=priority,
        )["Rules"][0]


class IamClient:
    def __init__(self, session):
        self.client = session.client("iam")

    def get_role(self, role_name):
        try:
            return self.client.get_role(RoleName=role_name)["Role"]
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "NoSuchEntity":
                return None
            raise exc


class AcmClient:
    def __init__(self, session):
        self.client = session.client("acm")

    def get_certificate_for_domain(self, domain_name):
        certificates = self.client.list_certificates(CertificateStatuses=["ISSUED"])[
            "CertificateSummaryList"
        ]
        for certificate in certificates:
            if certificate["DomainName"] == domain_name:
                return certificate
        return None


class EC2Client:
    def __init__(self, session):
        self.client = session.client("ec2")
        self.resource = session.resource("ec2")

    def get_security_group(self, group_name):
        security_groups = self.client.describe_security_groups(
            Filters=[{"Name": "group-name", "Values": [group_name]}],
        )["SecurityGroups"]
        if security_groups:
            return self.resource.SecurityGroup(security_groups[0]["GroupId"])
        return None

    def get_security_group_by_id(self, group_id):
        return self.resource.SecurityGroup(group_id)

    def create_security_group(self, name, description, vpc_id):
        return self.resource.SecurityGroup(
            self.client.create_security_group(
                Description=description, GroupName=name, VpcId=vpc_id
            )["GroupId"]
        )


class LogsClient:
    def __init__(self, session):
        self.client = session.client("logs")

    def create_log_group(self, name):
        self.client.create_log_group(logGroupName=name)
        return self.get_log_group(name)

    def get_log_group(self, name):
        log_groups = self.client.describe_log_groups(logGroupNamePrefix=name)[
            "logGroups"
        ]
        if log_groups:
            return log_groups[0]
        return None

    def filter_log_messages(
        self, log_group_name, start_time=None, end_time=None, pattern=None, limit=1000
    ):
        if start_time is None:
            start_time = datetime.datetime.min.replace(year=1970)
        if end_time is None:
            end_time = datetime.datetime.utcnow()
        if limit is None:
            limit = 1000

        events = self.client.filter_log_events(
            logGroupName=log_group_name,
            startTime=int(start_time.timestamp() * 1000),
            endTime=int(end_time.timestamp() * 1000),
            filterPattern=pattern or " ",
            limit=limit,
        )["events"]

        return [event["message"] for event in events]

    def wait_until_log_message_matches_pattern(
        self, log_group_name, pattern, poll_interval_in_s=6, max_intervals=30
    ):
        start_time = datetime.datetime.fromtimestamp(request_time_from_ntp())
        messages = []
        for i in range(max_intervals):
            messages = self.filter_log_messages(
                log_group_name=log_group_name,
                start_time=start_time,
                pattern=pattern,
                limit=1,
            )

            if messages or i == max_intervals:
                break

            time.sleep(poll_interval_in_s)

        if not messages:
            return None

        return messages[0]


class SecretsManagerClient:
    def __init__(self, session):
        self.client = session.client("secretsmanager")

    def create_secret(self, name, value):
        self.client.create_secret(Name=name, SecretString=value)

    def get_secret(self, name):
        for secret in self.client.list_secrets(
            Filters=[{"Key": "name", "Values": [name]}]
        )["SecretList"]:
            if secret["Name"] == name:
                return secret


def get_ecs_task_execution_role_arn(iam_client, role_name):
    role = iam_client.get_role(role_name)
    if not role:
        logger.error(f"Can not find ECS task execution role `{role_name}`.")
    logger.debug(f'ECS task execution role ARN is `{role["Arn"]}`')
    return role["Arn"]


def get_code_deploy_service_role_arn(iam_client, role_name):
    role = iam_client.get_role(role_name)
    if not role:
        logger.error(f"Can not find CodeDeploy service role `{role_name}`.")
    logger.debug(f'CodeDeploy service role ARN is `{role["Arn"]}`')
    return role["Arn"]


def compare_task_defs(local_task_def, server_task_dev):
    diff_full = dictdiffer.diff(local_task_def, server_task_dev)
    diff_lhs_changes = [change for change in diff_full if change[0] != "add"]
    if diff_lhs_changes:
        return diff_lhs_changes


def create_or_update_outdated_task_definition(
    ecs_client,
    secrets_manager_client,
    name,
    task_defs_path,
    service_id,
    environment,
    ecs_task_execution_role_arn,
    secrets_prefix,
    dry_run,
    injects=None,
):
    service_local_task_def = load_local_task_defs(
        name,
        task_defs_path,
        service_id,
        environment,
        ecs_task_execution_role_arn,
        secrets_manager_client,
        secrets_prefix,
    )
    if injects is None:
        injects = []
    for inject in injects:
        inject(service_local_task_def)
    server_task_dev = ecs_client.get_task_definition(service_local_task_def["family"])
    service_local_task_def_diff = compare_task_defs(
        service_local_task_def, server_task_dev
    )
    if not service_local_task_def_diff:
        return server_task_dev, False

    logger.info(f"Task definition needs to be updated for `{name}`.")
    logger.debug(f"Task definition diff:\n{pformat(list(service_local_task_def_diff))}")
    service_new_task_def = service_local_task_def
    if not dry_run:
        service_new_task_def = ecs_client.create_or_update_task_def(
            service_local_task_def
        )
        logger.info(f"Updated task definition for `{name}`.")
    return service_new_task_def, True


def run_task(
    ecs_client,
    task_def,
    subnet,
    security_group,
    dry_run,
    public_ip=False,
    wait_until_running=False,
    wait_until_log_message_matches_pattern=False,
    logs_client=None,
):
    logger.info(f'Task to be run: `{task_def["family"]}`')

    if dry_run:
        return True

    task = ecs_client.run_task(
        task_def["family"],
        subnet=subnet,
        security_group=security_group.id,
        public_ip=public_ip,
    )
    logger.info(f'Started task `{task_def["family"]}`.')

    if wait_until_running is False:
        return True

    logger.info(f"Wait until task is running (ARN: {task['taskArn']}).")
    try:
        ecs_client.wait_until_task_is_running(task["taskArn"])
    except botocore.exceptions.WaiterError as e:
        logger.error(f"Task did not enter running state: {e}")
        return False

    if wait_until_log_message_matches_pattern is False or logs_client is None:
        return True

    logger.info(
        f"Wait for log message pattern: `{wait_until_log_message_matches_pattern}`."
    )
    log_group_name = task_def["containerDefinitions"][0]["logConfiguration"]["options"][
        "awslogs-group"
    ]
    message = logs_client.wait_until_log_message_matches_pattern(
        log_group_name=log_group_name, pattern=wait_until_log_message_matches_pattern
    )
    if not message:
        logger.error("Could not find log match for message pattern.")
        return False

    logger.info(f"Found message pattern match: {message}")
    logger.info(message.strip())

    return True


def get_service_for_deployment_group(code_deploy_client, deployment_group):
    deployment_group_info = code_deploy_client.get_deployment_group(deployment_group)
    service = deployment_group_info["ecsServices"][0]["serviceName"]
    logger.debug(
        f"Service `{service}` obtained from deployment group `{deployment_group}`."
    )
    return service


def update_service(ecs_client, service, task_def, dry_run):
    logger.info(f"Service to be updated: `{service}`")

    if not dry_run:
        ecs_client.update_service(
            service, task_definition=task_def["family"], force_new_deployment=True
        )
        logger.info(f"Updated service `{service}`.")


def create_deploy_app_revision(ecs_client, service, task_def, rev_template_file_path):
    service_desc = ecs_client.get_service(service)

    with open(rev_template_file_path, "r") as f:
        rev_template = f.read()

    return Template(rev_template).substitute(
        task_def_arn=task_def["taskDefinitionArn"],
        container_name=service_desc["loadBalancers"][0]["containerName"],
        container_port=service_desc["loadBalancers"][0]["containerPort"],
    )


def deploy_deployment_group_service(
    code_deploy_client, ecs_client, dry_run, deployment_group, service, task_def
):
    logger.info(f"Deployment group to be deployed: `{deployment_group}`")

    if "taskDefinitionArn" in task_def:
        revision = create_deploy_app_revision(
            ecs_client=ecs_client,
            service=service,
            task_def=task_def,
            rev_template_file_path="code-deploy-app-revision.json.tmpl",
        )
        logger.debug(f"Revision for deployment group `{deployment_group}`: {revision}")

    if not dry_run:
        code_deploy_client.deploy_group(deployment_group, revision)
        logger.info(f"Deployed group `{deployment_group}`.")


def get_or_create_cluster(ecs_client, dry_run):
    cluster = ecs_client.get_cluster()
    if cluster:
        logger.debug(
            f"Cluster `{ecs_client.cluster_name}` already exists. "
            f'ARN is: `{cluster["clusterArn"]}`.'
        )
        return cluster, False

    logger.info(f"Cluster `{ecs_client.cluster_name}` needs to be created.")
    if not dry_run:
        cluster = ecs_client.create_cluster()
        logger.info(f'Created cluster `{cluster["clusterName"]}`')
    return cluster, True


def get_or_create_load_balancer(
    elbv2_client, dry_run, subnets=None, security_group=None, idle_timeout=None
):
    load_balancer = elbv2_client.get_load_balancer()
    if load_balancer:
        logger.debug(
            f"Load balancer `{elbv2_client.load_balancer_name}` already exists. "
            f'ARN is: `{load_balancer["LoadBalancerArn"]}`.'
        )
        return load_balancer, False

    logger.info(
        f"Load balancer `{elbv2_client.load_balancer_name}` needs to be created."
    )
    if not dry_run:
        if not subnets:
            raise EcsDeployException(
                ERROR_CREATE_LOAD_BALANCER_ARGUMENTS_MISSING,
                "Please provide load balancer `subnets`.",
            )
        load_balancer = elbv2_client.create_load_balancer(
            subnets=subnets, security_group=security_group, idle_timeout=idle_timeout
        )
        logger.info(f'Created load balancer `{load_balancer["LoadBalancerName"]}`')
    return load_balancer, True


def get_or_create_target_group(elbv2_client, dry_run, name, vpc_id=None):
    target_group = elbv2_client.get_target_group(name)
    if target_group:
        logger.debug(
            f"Target group `{name}` already exists. "
            f'ARN is: `{target_group["TargetGroupArn"]}`.'
        )
        return target_group, False

    logger.info(f"Target group `{name}` needs to be created.")
    if not dry_run:
        if not vpc_id:
            raise EcsDeployException(
                ERROR_CREATE_LOAD_BALANCER_TARGET_GROUP_ARGUMENTS_MISSING,
                "Please provide `VPC ID` in order to create the target group.",
            )
        target_group = elbv2_client.create_target_group(name=name, vpc_id=vpc_id)
        logger.info(f'Created target group `{target_group["TargetGroupName"]}`')
    return target_group, True


def create_load_balancer_security_group_https_ingress_if_not_exists(
    security_group, dry_run
):
    for rule in security_group.ip_permissions:
        if (
            rule["FromPort"] == 443
            and rule["ToPort"] == 443
            and rule["IpProtocol"].lower() == "tcp"
            and {"CidrIp": "0.0.0.0/0"} in rule["IpRanges"]
        ):
            logger.debug(f"Load balancer inbound rule for HTTPS already exists.")
            return False

    logger.info(f"Load balancer inbound rule for HTTPS needs to be created.")
    if not dry_run:
        security_group.authorize_ingress(
            FromPort=443,
            ToPort=443,
            IpProtocol="tcp",
            IpRanges=[{"CidrIp": "0.0.0.0/0"}],
        )
        logger.info(f"Created inbound rule for load balancer.")
    return True


def create_service_security_group_ingress_for_other_service_group_if_not_exists(
    security_group, other_security_group, dry_run
):
    for rule in security_group.ip_permissions:
        if (
            rule["FromPort"] == 0
            and rule["ToPort"] == 65535
            and rule["IpProtocol"].lower() == "tcp"
            and other_security_group.id
            in [pair["GroupId"] for pair in rule["UserIdGroupPairs"]]
        ):
            logger.debug(
                f"{security_group.group_name}: Service security group inbound rule for "
                f"{other_security_group.group_name} already exists."
            )
            return False

    logger.info(
        f"{security_group.group_name}: Service security group inbound rule to allow "
        f"{other_security_group.group_name} needs to be created."
    )
    if not dry_run:
        security_group.authorize_ingress(
            IpPermissions=[
                {
                    "FromPort": 0,
                    "ToPort": 65535,
                    "IpProtocol": "tcp",
                    "UserIdGroupPairs": [{"GroupId": other_security_group.id}],
                }
            ]
        )
        logger.info(
            f"{security_group.group_name}: Created service security group inbound rule to allow "
            f"{other_security_group.group_name} access."
        )
    return True


def create_service_security_group_ingress_for_load_balancer_if_not_exists(
    security_group, load_balancer_sg, dry_run
):
    return create_service_security_group_ingress_for_other_service_group_if_not_exists(
        security_group, load_balancer_sg, dry_run
    )


def create_service_security_group_ingress_for_service_if_not_exists(
    security_group, service_sg, dry_run
):
    return create_service_security_group_ingress_for_other_service_group_if_not_exists(
        security_group, service_sg, dry_run
    )


def create_database_security_group_ingress_if_not_exists(
    ec2_client, dry_run, service_sg, database_sg_name, database_port
):
    database_sg = ec2_client.get_security_group(database_sg_name)
    if not database_sg:
        raise EcsDeployException(
            ERROR_DATABASE_SECURITY_GROUP_ID_DOES_NOT_EXIST,
            f"Database security group `{database_sg_name}` does not exists.",
        )

    for rule in database_sg.ip_permissions:
        if (
            rule["FromPort"] == database_port
            and rule["ToPort"] == database_port
            and rule["IpProtocol"].lower() == "tcp"
            and service_sg.id in [pair["GroupId"] for pair in rule["UserIdGroupPairs"]]
        ):
            logger.debug(
                f"Database security group inbound rule for service already exists."
            )
            return False

    logger.info(
        f"Database security group inbound rule to allow service needs to be created."
    )
    if not dry_run:
        database_sg.authorize_ingress(
            IpPermissions=[
                {
                    "FromPort": database_port,
                    "ToPort": database_port,
                    "IpProtocol": "tcp",
                    "UserIdGroupPairs": [{"GroupId": service_sg.id}],
                }
            ]
        )
        logger.info(
            f"Created database security group inbound rule to allow service access."
        )
    return True


def _get_or_create_security_group(
    resource_name,
    ec2_client,
    dry_run,
    security_group_name,
    ingress_rules: typing.Iterable[Ec2IpPermission] = None,
    vpc_id=None,
):
    security_group = ec2_client.get_security_group(security_group_name)
    if security_group:
        logger.debug(
            f"Security group `{security_group_name}` for `{resource_name}` already exists. "
            f"Group ID is: `{security_group.group_id}`."
        )
        return security_group, False

    logger.info(
        f"Security group `{security_group_name}` "
        f"for `{resource_name}` needs to be created."
    )
    if not dry_run:
        if not vpc_id:
            raise EcsDeployException(
                ERROR_CREATE_SERVICE_SECURITY_GROUP_ARGUMENTS_MISSING,
                f"Please provide `VPC ID` in order to create the security group for `{resource_name}`.",
            )
        security_group = ec2_client.create_security_group(
            name=security_group_name,
            description=f"SG  for {resource_name}.",
            vpc_id=vpc_id,
        )
        logger.info(
            f"Created security group `{security_group.group_name}` for `{resource_name}`."
        )

        if ingress_rules:
            existing_ingress_rules = [
                Ec2IpPermission(
                    protocol=rule["IpProtocol"].upper(),
                    from_port=rule["FromPort"],
                    to_port=rule["ToPort"],
                    cidr_ips=[range["CidrIp"] for range in rule["IpRanges"]],
                )
                for rule in security_group.ip_permissions
            ]

            non_existing_ingress_rule = [
                rule for rule in ingress_rules if rule not in existing_ingress_rules
            ]

            if non_existing_ingress_rule:
                security_group.authorize_ingress(
                    IpPermissions=[
                        {
                            "IpProtocol": ip_permission.protocol.lower(),
                            "FromPort": ip_permission.from_port,
                            "ToPort": ip_permission.to_port,
                            "IpRanges": [
                                {"CidrIp": cidr_ip}
                                for cidr_ip in ip_permission.cidr_ips
                            ],
                        }
                        for ip_permission in ingress_rules
                    ]
                )

                logger.info(
                    f"Created ingress rules for security group `{security_group.group_name}`."
                )

    return security_group, True


def get_container_def_from_task_def(service_id, task_def, required=True):
    container_def = None
    for container_def in task_def["containerDefinitions"]:
        if container_def["name"] == f"{service_id}-app":
            return container_def

    if required:
        assert (
            container_def
        ), f"Can not find container definition `{service_id}-app` for service `{service_id}`."


def get_task_def_port_mapping(task_def, service_id):
    container_def = get_container_def_from_task_def(service_id, task_def)
    if "portMappings" not in container_def:
        return None
    if not container_def["portMappings"]:
        return None
    return container_def["portMappings"][0]


def _get_ingress_rules_from_task_def(task_def, service_id):
    port_map = get_task_def_port_mapping(task_def, service_id)
    if not port_map:
        return []
    return [
        Ec2IpPermission(
            protocol=port_map["protocol"].upper(),
            from_port=port_map["hostPort"],
            to_port=port_map["hostPort"],
            cidr_ips=["0.0.0.0/0"],
        )
    ]


def get_or_create_security_group(
    ec2_client,
    dry_run,
    security_group_name,
    name,
    service_id,
    update_ingress_rules_from_task_def_port_mapping=False,
    task_def=None,
    load_balancer_sg=None,
    vpc_id=None,
):

    ingress_rules = []
    if update_ingress_rules_from_task_def_port_mapping:
        assert (
            task_def is not None
        ), "Please provide `task_def` if `update_ingress_rules_from_task_def_port_mapping` is `true`."
        ingress_rules = _get_ingress_rules_from_task_def(task_def, service_id)

    sg, created = _get_or_create_security_group(
        resource_name=name,
        ec2_client=ec2_client,
        dry_run=dry_run,
        ingress_rules=ingress_rules,
        security_group_name=security_group_name,
        vpc_id=vpc_id,
    )

    if not load_balancer_sg:
        # Service is not connected to a load balancer.
        # Nothing more to do then.
        return sg, created

    if not sg:
        # `sg` might be `None` if this is a dry run
        return sg, created

    create_service_security_group_ingress_for_load_balancer_if_not_exists(
        security_group=sg, load_balancer_sg=load_balancer_sg, dry_run=dry_run
    )

    return sg, created


def get_or_create_load_balancer_security_group(
    ec2_client, dry_run, security_group_name, load_balancer_name, vpc_id=None
):

    sg, created = _get_or_create_security_group(
        resource_name=load_balancer_name,
        ec2_client=ec2_client,
        dry_run=dry_run,
        security_group_name=security_group_name,
        vpc_id=vpc_id,
    )

    # `sg` might be `None` if this is a dry run
    if sg:
        create_load_balancer_security_group_https_ingress_if_not_exists(
            security_group=sg, dry_run=dry_run
        )

    return sg, created


def get_or_create_discovery_service_namespace(
    discovery_client: ServiceDiscoveryClient, namespace_name, vpc_id, dry_run
):
    namespace = discovery_client.get_namespace(namespace_name)
    if namespace:
        logger.debug(
            f"Private DNS namespace `{namespace_name}` already exists. "
            f'ARN is: `{namespace["Arn"]}`.'
        )
        return namespace, False

    logger.info(
        f"Private DNS namespace `{namespace_name}` for service discovery needs to be created."
    )
    if dry_run:
        return None, True

    namespace = discovery_client.create_private_namespace(namespace_name, vpc_id)
    logger.info(f"Private DNS namespace `{namespace_name}` created.")
    return namespace, True


def get_or_create_discovery_service(
    discovery_client: ServiceDiscoveryClient,
    namespace_name,
    service_name,
    vpc_id,
    dry_run,
):
    namespace, created = get_or_create_discovery_service_namespace(
        discovery_client, namespace_name, vpc_id, dry_run
    )

    if namespace is None:
        return None, created

    service = discovery_client.get_service(service_name)
    if service:
        logger.debug(
            f'Discovery service `{service["Name"]}` already exists. '
            f'ARN is: `{service["Arn"]}`.'
        )
        return service, False

    logger.info(f"Discovery Service `{service_name}` needs to be created.")

    if dry_run:
        return None, True

    service = discovery_client.create_service(service_name, namespace)
    logger.info(f'Created discovery service `{service["Name"]}`')
    return service, True


def get_or_create_service(
    ecs_client,
    dry_run,
    name,
    task_def,
    security_group,
    service_discovery,
    service_id,
    load_balancer_default_target_group=None,
    subnet=None,
    deployment_controller=None,
):
    service = ecs_client.get_service(name)
    if service:
        logger.debug(
            f"Service `{name}` already exists. " f'ARN is: `{service["serviceArn"]}`.'
        )
        return service, False

    logger.info(f"Service `{name}` needs to be created.")

    if not dry_run:
        if not subnet:
            raise EcsDeployException(
                ERROR_CREATE_SERVICE_ARGUMENTS_MISSING,
                f"Please provide `service subnet` in order to "
                f"create the service `{name}`.",
            )

        load_balancer_target_group_arn = None
        if load_balancer_default_target_group:
            load_balancer_target_group_arn = load_balancer_default_target_group[
                "TargetGroupArn"
            ]

        service = ecs_client.create_service(
            name=name,
            container_def=get_container_def_from_task_def(service_id, task_def),
            family=task_def["family"],
            subnet=subnet,
            security_group=security_group,
            load_balancer_target_group_arn=load_balancer_target_group_arn,
            deployment_controller=deployment_controller,
            service_discovery_arn=service_discovery["Arn"],
        )

        logger.info(f'Created service `{service["serviceName"]}`')
    return service, True


def get_or_create_application(code_deploy_client, dry_run):
    app_id = code_deploy_client.get_application()
    if app_id:
        logger.debug(
            f"CodeDeploy application `{code_deploy_client.app_name}` already exists. "
            f"Application ID is: `{app_id}`."
        )
        return app_id, False

    logger.info(
        f"CodeDeploy application `{code_deploy_client.app_name}` needs to be created."
    )
    if not dry_run:
        app_id = code_deploy_client.create_application()
        logger.info(f"Created CodeDeploy application `{app_id}`")
    return app_id, True


def get_or_create_deployment_group(
    code_deploy_client,
    dry_run,
    name,
    listener,
    target_group_1,
    target_group_2,
    service_role_arn,
    service_name,
    cluster_name,
):
    deployment_group = code_deploy_client.get_deployment_group(name)
    if deployment_group:
        logger.debug(
            f"Deployment group `{name}` already exists. "
            f'Deployment group ID is: `{deployment_group["deploymentGroupId"]}`.'
        )
        return deployment_group, False

    logger.info(f"Deployment group `{name}` needs to be created.")
    if not dry_run:
        deployment_group = code_deploy_client.create_deployment_group(
            name=name,
            target_group_1_name=target_group_1["TargetGroupName"],
            target_group_2_name=target_group_2["TargetGroupName"],
            listener_arn=listener["ListenerArn"],
            service_role_arn=service_role_arn,
            service_name=service_name,
            cluster_name=cluster_name,
        )
        logger.info(f"Created deployment group `{name}`")
    return deployment_group, True


def _find_free_priority(elbv2_client, listener_arn, priority_start):
    priorities = [
        int(rule["Priority"])
        for rule in elbv2_client.get_rules(listener_arn)
        if rule["Priority"].isdigit()
    ]
    for priority in range(priority_start, 1000):
        if priority not in priorities:
            return priority
    return None


def get_or_create_listener_host_header_rule(
    elbv2_client,
    dry_run,
    listener,
    target_group,
    service_id,
    domain_name,
    priority=None,
):
    host_header = f"{service_id}.{domain_name}"
    rule = elbv2_client.get_rule_for_host_header(
        listener_arn=listener["ListenerArn"], host_header=host_header
    )
    if rule:
        logger.debug(
            f"Host-header rule for host `{host_header}` already exists. "
            f'ARN is: `{rule["RuleArn"]}`.'
        )
        return rule, False

    logger.info(f"Host-header rule for host `{host_header}` needs to be created.")

    if priority:
        priority = _find_free_priority(
            elbv2_client=elbv2_client,
            listener_arn=listener["ListenerArn"],
            priority_start=priority,
        )
        logger.info(f"Using priority `{priority}` for host header rule.")

    if not dry_run:
        rule = elbv2_client.create_host_header_rule(
            listener_arn=listener["ListenerArn"],
            host_header=host_header,
            target_group_arn=target_group["TargetGroupArn"],
            priority=priority,
        )
        logger.info(f"Created host-header rule for host `{host_header}`.")
    return rule, True


def get_or_create_https_listener(
    elbv2_client, acm_client, dry_run, load_balancer, target_group, domain_name=None
):
    listener = elbv2_client.get_https_listener(load_balancer["LoadBalancerArn"])
    if listener:
        logger.debug(
            f'Load balancer HTTPS listener for `{load_balancer["LoadBalancerName"]}` already exists. '
            f'ARN is: `{listener["LoadBalancerArn"]}`.'
        )
        return listener, False

    logger.info(
        f'Load balancer HTTPS listener for `{load_balancer["LoadBalancerName"]}` needs to be created.'
    )

    if not domain_name:
        raise EcsDeployException(
            ERROR_CREATE_LOAD_BALANCER_HTTPS_LISTENER_ARGUMENTS_MISSING,
            f"Please provide a `domain name` in order to create the load balancer HTTPS listener.",
        )

    certificate = acm_client.get_certificate_for_domain(domain_name)
    if not certificate:
        raise EcsDeployException(
            ERROR_CREATE_LOAD_BALANCER_HTTPS_LISTENER_CERTIFICATE_NOT_FOUND,
            f"Can not find an SSL certificate for domain `{domain_name}`.",
        )

    if not dry_run:
        listener = elbv2_client.create_https_listener(
            load_balancer_arn=load_balancer["LoadBalancerArn"],
            target_group_arn=target_group["TargetGroupArn"],
            certificate_arn=certificate["CertificateArn"],
        )
        logger.info(
            f'Created HTTPS listener for `{load_balancer["LoadBalancerName"]}`.'
        )
    return listener, True


def get_or_create_log_groups(logs_client, dry_run, task_def):
    return [
        get_or_create_log_group_for_container(
            container_def["logConfiguration"], logs_client, dry_run
        )
        for container_def in task_def["containerDefinitions"]
        if "logConfiguration" in container_def
    ]


def get_or_create_log_group_for_container(log_configuration, logs_client, dry_run):
    log_group_name = log_configuration["options"]["awslogs-group"]
    log_group = logs_client.get_log_group(log_group_name)
    if log_group:
        logger.debug(
            f"Log group `{log_group_name}` already exists. "
            f'ARN is: `{log_group["arn"]}`.'
        )
        return log_group, False

    logger.info(f"Log group `{log_group_name}` needs to be created.")
    if not dry_run:
        log_group = logs_client.create_log_group(log_group_name)
        logger.info(f'Created log group `{log_group["logGroupName"]}`')
    return log_group, True


def create_s3_bucket_if_not_exists(s3_client, dry_run, bucket_name):
    if s3_client.bucket_exists(bucket_name):
        return
    logger.info(f"Create bucket {bucket_name}")
    if dry_run:
        return
    s3_client.create_private_bucket(bucket_name)


def get_or_create_load_balancer_configuration_for_service(
    service_id,
    session,
    load_balancer_name,
    load_balancer_sg_name,
    vpc_id,
    load_balancer_subnets,
    load_balancer_idle_timeout,
    load_balancer_domain_name,
    load_balancer_service_tg_name,
    dry_run,
    n_target_groups=1,
):

    assert n_target_groups > 0, "At least one target group needs to be created."
    target_groups = []
    elbv2_client = ELBv2Client(session, load_balancer_name)
    ec2_client = EC2Client(session)
    acm_client = AcmClient(session)

    load_balancer_sg, _ = get_or_create_load_balancer_security_group(
        ec2_client=ec2_client,
        dry_run=dry_run,
        security_group_name=load_balancer_sg_name,
        load_balancer_name=load_balancer_name,
        vpc_id=vpc_id,
    )
    load_balancer, _ = get_or_create_load_balancer(
        elbv2_client=elbv2_client,
        dry_run=dry_run,
        subnets=load_balancer_subnets,
        security_group=load_balancer_sg,
        idle_timeout=load_balancer_idle_timeout,
    )

    for target_group_n in range(n_target_groups):
        target_group, _ = get_or_create_target_group(
            elbv2_client=elbv2_client,
            dry_run=dry_run,
            name=f"{load_balancer_service_tg_name[:29]}-{target_group_n + 1}",
            vpc_id=vpc_id,
        )
        target_groups.append(target_group)

    listener, created_listener = get_or_create_https_listener(
        elbv2_client=elbv2_client,
        acm_client=acm_client,
        dry_run=dry_run,
        load_balancer=load_balancer,
        target_group=target_groups[0],
        domain_name=load_balancer_domain_name,
    )
    # if listener has been created target group was already registered as default
    if not created_listener:
        get_or_create_listener_host_header_rule(
            elbv2_client=elbv2_client,
            dry_run=dry_run,
            listener=listener,
            target_group=target_groups[0],
            service_id=service_id,
            domain_name=load_balancer_domain_name,
            priority=50,
        )

    return load_balancer, load_balancer_sg, listener, target_groups


def add_access_to_service(
    ecs_client, ec2_client, target_service_name, source_security_group, dry_run
):
    service = ecs_client.get_service(target_service_name)
    if not service:
        raise EcsDeployException(
            ERROR_SERVICE_DOES_NOT_EXIST,
            f"Target service {target_service_name} does not exist.",
        )
    target_security_group_id = service["networkConfiguration"]["awsvpcConfiguration"][
        "securityGroups"
    ][0]
    target_security_group = ec2_client.get_security_group_by_id(
        target_security_group_id
    )
    create_service_security_group_ingress_for_service_if_not_exists(
        target_security_group, source_security_group, dry_run
    )


@dataclass
class Service:
    service_name: str
    service_sg_name: str
    service: typing.Mapping[str, any]
    cluster: typing.Mapping[str, any]
    task_def: typing.Mapping[str, any]
    load_balancer_service_tg_name: str
    load_balancer: typing.Mapping[str, any]
    load_balancer_sg: object
    listener: typing.Mapping[str, any]
    target_groups: typing.List[typing.Mapping[str, any]]
    service_discovery: typing.Mapping[str, any]
    log_groups: typing.List[typing.Mapping[str, any]]


def _create_service_command(session, args, use_code_deploy_blue_green=False):
    ecs_client = EcsClusterDeployClient(session, args.cluster_name)
    ec2_client = EC2Client(session)
    iam_client = IamClient(session)
    logs_client = LogsClient(session)
    discovery_client = ServiceDiscoveryClient(session)
    secrets_manager_client = SecretsManagerClient(session)

    service_name = args.service_name.format(SERVICE_ID=args.service_id)
    service_sg_name = None
    if args.service_sg_name:
        service_sg_name = args.service_sg_name.format(SERVICE_ID=args.service_id)
    load_balancer_service_tg_name = args.load_balancer_service_tg_name.format(
        SERVICE_ID=args.service_id
    )

    ecs_task_execution_role_arn = get_ecs_task_execution_role_arn(
        iam_client=iam_client, role_name=args.ecs_task_execution_role_name
    )
    cluster, _ = get_or_create_cluster(ecs_client=ecs_client, dry_run=args.dry_run)
    task_def_injects = None
    if args.config_s3_mount_bucket and args.config_s3_mount_path_map:
        s3_client = S3Client(session)
        create_s3_bucket_if_not_exists(
            s3_client, args.dry_run, args.config_s3_mount_bucket
        )
        task_def_injects = partial(
            sync_config_s3_mount_and_inject_task_def,
            bucket_name=args.config_s3_mount_bucket,
            service_name=service_name,
            path_map=args.config_s3_mount_path_map,
            dry_run=args.dry_run,
        )
    task_def, _ = create_or_update_outdated_task_definition(
        ecs_client=ecs_client,
        secrets_manager_client=secrets_manager_client,
        name=service_name,
        task_defs_path=args.task_defs_path,
        service_id=args.service_id,
        environment=args.environment,
        ecs_task_execution_role_arn=ecs_task_execution_role_arn,
        secrets_prefix=args.secrets_prefix,
        dry_run=args.dry_run,
        injects=[task_def_injects] if task_def_injects else None,
    )
    load_balancer = load_balancer_sg = listener = target_groups = None
    if use_code_deploy_blue_green or args.load_balancer:
        (
            load_balancer,
            load_balancer_sg,
            listener,
            target_groups,
        ) = get_or_create_load_balancer_configuration_for_service(
            service_id=args.service_id,
            session=session,
            load_balancer_name=args.load_balancer_name,
            load_balancer_sg_name=args.load_balancer_sg_name,
            vpc_id=args.vpc_id,
            load_balancer_subnets=args.load_balancer_subnets,
            load_balancer_idle_timeout=args.load_balancer_idle_timeout,
            load_balancer_domain_name=args.load_balancer_domain_name,
            load_balancer_service_tg_name=load_balancer_service_tg_name,
            dry_run=args.dry_run,
            n_target_groups=2 if use_code_deploy_blue_green else 1,
        )
    service_sg, _ = get_or_create_security_group(
        ec2_client=ec2_client,
        dry_run=args.dry_run,
        security_group_name=service_sg_name,
        name=service_name,
        service_id=args.service_id,
        load_balancer_sg=load_balancer_sg,
        vpc_id=args.vpc_id,
    )
    if args.depends_on:
        depends_on_service_name = args.service_name.format(SERVICE_ID=args.depends_on)
        add_access_to_service(
            ecs_client, ec2_client, depends_on_service_name, service_sg, args.dry_run
        )
    service_discovery, _ = get_or_create_discovery_service(
        discovery_client=discovery_client,
        namespace_name=args.service_discovery_namespace,
        service_name=args.service_id,
        vpc_id=args.vpc_id,
        dry_run=args.dry_run,
    )
    service, _ = get_or_create_service(
        ecs_client=ecs_client,
        dry_run=args.dry_run,
        name=service_name,
        task_def=task_def,
        security_group=service_sg,
        service_discovery=service_discovery,
        service_id=args.service_id,
        subnet=args.service_subnet,
        load_balancer_default_target_group=target_groups[0] if target_groups else None,
        deployment_controller="CODE_DEPLOY" if use_code_deploy_blue_green else None,
    )
    log_groups, _ = zip(
        *get_or_create_log_groups(
            logs_client=logs_client, dry_run=args.dry_run, task_def=task_def
        )
    )

    service_obj = Service(
        service_name=service_name,
        service_sg_name=service_sg_name,
        service=service,
        cluster=cluster,
        task_def=task_def,
        load_balancer_service_tg_name=load_balancer_service_tg_name,
        load_balancer=load_balancer,
        load_balancer_sg=load_balancer_sg,
        listener=listener,
        target_groups=target_groups,
        service_discovery=service_discovery,
        log_groups=log_groups,
    )

    if not service_sg:
        # `service_sg` might be None if this is a dry-run
        return service_obj

    # if `args.database_sg_name` is not provided ignore any database access rules for the service
    if args.database_sg_name:
        create_database_security_group_ingress_if_not_exists(
            ec2_client=ec2_client,
            dry_run=args.dry_run,
            service_sg=service_sg,
            database_sg_name=args.database_sg_name,
            database_port=args.database_port,
        )

    return service_obj


def create_rolling_background_service_command(args):
    """
    Create ECS service without load balancer connection or public IP and
    with the ECS based rolling deployment strategy
    """
    session = get_boto_session_from_args(args)
    _create_service_command(session, args)
    return 0


def create_blue_green_service_command(args):
    """
    Create ECS service with a front-up load-balancer and
    with the code deploy blue green strategy
    """
    session = get_boto_session_from_args(args)
    iam_client = IamClient(session)
    code_deploy_client = CodeDeployClient(session, args.code_deploy_app_name)
    deployment_group_name = args.deployment_group_name.format(
        SERVICE_ID=args.service_id
    )

    service_obj = _create_service_command(
        session, args, use_code_deploy_blue_green=True
    )

    code_deploy_service_role_arn = get_code_deploy_service_role_arn(
        iam_client=iam_client, role_name=args.code_deploy_service_role_name
    )
    get_or_create_application(
        code_deploy_client=code_deploy_client, dry_run=args.dry_run
    )
    get_or_create_deployment_group(
        code_deploy_client=code_deploy_client,
        dry_run=args.dry_run,
        name=deployment_group_name,
        listener=service_obj.listener,
        target_group_1=service_obj.target_groups[0],
        target_group_2=service_obj.target_groups[1],
        service_role_arn=code_deploy_service_role_arn,
        service_name=service_obj.service_name,
        cluster_name=args.cluster_name,
    )

    return 0


def run_task_command(args):
    """
    Create task definition and security group with database access.
    Obtain security group ingress rules from tak definitions container port mapping.
    """
    session = get_boto_session_from_args(args)
    ecs_client = EcsClusterDeployClient(session, args.cluster_name)
    ec2_client = EC2Client(session)
    iam_client = IamClient(session)
    logs_client = LogsClient(session)
    secrets_manager_client = SecretsManagerClient(session)

    task_name = args.task_name.format(SERVICE_ID=args.service_id)
    task_sg_name = None
    if args.task_sg_name:
        task_sg_name = args.task_sg_name.format(SERVICE_ID=args.service_id)

    ecs_task_execution_role_arn = get_ecs_task_execution_role_arn(
        iam_client=iam_client, role_name=args.ecs_task_execution_role_name
    )
    get_or_create_cluster(ecs_client=ecs_client, dry_run=args.dry_run)
    task_def, _ = create_or_update_outdated_task_definition(
        ecs_client=ecs_client,
        secrets_manager_client=secrets_manager_client,
        name=task_name,
        task_defs_path=args.task_defs_path,
        service_id=args.service_id,
        environment=args.environment,
        ecs_task_execution_role_arn=ecs_task_execution_role_arn,
        secrets_prefix=args.secrets_prefix,
        dry_run=args.dry_run,
    )

    task_has_port_map = get_task_def_port_mapping(task_def, args.service_id)
    task_sg, _ = get_or_create_security_group(
        ec2_client=ec2_client,
        dry_run=args.dry_run,
        security_group_name=task_sg_name,
        service_id=args.service_id,
        update_ingress_rules_from_task_def_port_mapping=task_has_port_map,
        task_def=task_def,
        name=task_name,
        vpc_id=args.vpc_id,
    )
    get_or_create_log_groups(
        logs_client=logs_client, dry_run=args.dry_run, task_def=task_def
    )

    if not task_sg:
        # `task_sg` might be None if this is a dry-run
        return 0

    if args.database_sg_name:
        create_database_security_group_ingress_if_not_exists(
            ec2_client=ec2_client,
            dry_run=args.dry_run,
            service_sg=task_sg,
            database_sg_name=args.database_sg_name,
            database_port=args.database_port,
        )

    if not run_task(
        ecs_client=ecs_client,
        task_def=task_def,
        subnet=args.task_subnet,
        security_group=task_sg,
        dry_run=args.dry_run,
        public_ip=True,  # always True to allow public outbound access for pulling from ECR,
        wait_until_running=args.wait_until_task_running,
        wait_until_log_message_matches_pattern=args.wait_until_log_message_matches_pattern,
        logs_client=logs_client,
    ):
        return -1

    return 0


def deploy_rolling_service_command(args):
    service_name = args.service_name.format(SERVICE_ID=args.service_id)

    session = get_boto_session_from_args(args)
    ecs_client = EcsClusterDeployClient(session, args.cluster_name)
    iam_client = IamClient(session)
    secrets_manager_client = SecretsManagerClient(session)

    ecs_task_execution_role_arn = get_ecs_task_execution_role_arn(
        iam_client, args.ecs_task_execution_role_name
    )

    task_def_injects = None
    if args.config_s3_mount_bucket and args.config_s3_mount_path_map:
        s3_client = S3Client(session)
        create_s3_bucket_if_not_exists(
            s3_client, args.dry_run, args.config_s3_mount_bucket
        )
        task_def_injects = partial(
            sync_config_s3_mount_and_inject_task_def,
            bucket_name=args.config_s3_mount_bucket,
            service_name=service_name,
            path_map=args.config_s3_mount_path_map,
            dry_run=args.dry_run,
        )

    task_def, _ = create_or_update_outdated_task_definition(
        ecs_client,
        secrets_manager_client,
        service_name,
        args.task_defs_path,
        args.service_id,
        args.environment,
        ecs_task_execution_role_arn,
        args.secrets_prefix,
        args.dry_run,
        injects=[task_def_injects] if task_def_injects else None,
    )

    update_service(ecs_client, service_name, task_def, args.dry_run)

    return 0


def deploy_blue_green_service_command(args):
    service_name = args.service_name.format(SERVICE_ID=args.service_id)
    deployment_group_name = args.deployment_group_name.format(
        SERVICE_ID=args.service_id
    )

    session = get_boto_session_from_args(args)
    ecs_client = EcsClusterDeployClient(session, args.cluster_name)
    code_deploy_client = CodeDeployClient(session, args.code_deploy_app_name)
    iam_client = IamClient(session)
    secrets_manager_client = SecretsManagerClient(session)

    ecs_task_execution_role_arn = get_ecs_task_execution_role_arn(
        iam_client, args.ecs_task_execution_role_name
    )

    service = get_service_for_deployment_group(
        code_deploy_client, deployment_group_name
    )

    task_def_injects = None
    if args.config_s3_mount_bucket and args.config_s3_mount_path_map:
        s3_client = S3Client(session)
        create_s3_bucket_if_not_exists(
            s3_client, args.dry_run, args.config_s3_mount_bucket
        )
        task_def_injects = partial(
            sync_config_s3_mount_and_inject_task_def,
            bucket_name=args.config_s3_mount_bucket,
            service_name=service_name,
            path_map=args.config_s3_mount_path_map,
            dry_run=args.dry_run,
        )
    task_def, _ = create_or_update_outdated_task_definition(
        ecs_client,
        secrets_manager_client,
        service_name,
        args.task_defs_path,
        args.service_id,
        args.environment,
        ecs_task_execution_role_arn,
        args.secrets_prefix,
        args.dry_run,
        injects=[task_def_injects] if task_def_injects else None,
    )

    deploy_deployment_group_service(
        code_deploy_client=code_deploy_client,
        ecs_client=ecs_client,
        dry_run=args.dry_run,
        deployment_group=deployment_group_name,
        service=service,
        task_def=task_def,
    )


def _parser_add_default_env_arg(
    parser,
    env_var,
    long_name=None,
    short_name=None,
    default=None,
    required=False,
    env_func=get_environ_string,
    **kwargs,
):

    default = env_func(env_var, default, choices=kwargs.get("choices", None))
    if default == "lala":
        print(kwargs)

    if long_name is None:
        long_name = env_var.lower().replace("_", "-")

    option_strings = [f"--{long_name}"]
    if short_name:
        option_strings.append(f"-{short_name}")

    parser.add_argument(
        *option_strings,
        default=default,
        required=(not bool(default)) if required else False,
        **kwargs,
    )


def _parser_add_cluster_name(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "CLUSTER_NAME",
        required=required,
        help="ECS cluster name. See AWS documentation for more information.",
    )


def _parser_add_service_discovery_namespace(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "SERVICE_DISCOVERY_NAMESPACE",
        required=required,
        help="Private DNS namespace name for service discovery.",
    )


def _parser_add_code_deploy_app_name(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "CODE_DEPLOY_APP_NAME",
        required=required,
        help="CodeDeploy application name. See AWS documentation for more information.",
    )


def _parser_add_task_name(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "TASK_NAME",
        required=required,
        help="ECS Task name. Allows for substitution with {SERVICE_ID}.",
    )


def _parser_add_service_name(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "SERVICE_NAME",
        required=required,
        help="ECS Service name. Allows for substitution with {SERVICE_ID}.",
    )


def _parser_add_deployment_group_name(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "DEPLOYMENT_GROUP_NAME",
        required=required,
        help="CodeDeploy deployment group name. Allows for substitution with {SERVICE_ID}.",
    )


def _parser_add_service_id(parser, required=False):
    _parser_add_default_env_arg(
        parser, "SERVICE_ID", required=required, help="Service ID."
    )


def _parser_add_environment(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "ENVIRONMENT",
        required=required,
        choices=["production", "testing", "development"],
        help="Specify the environment: production, testing, or development.",
    )


def _parser_add_ecs_task_execution_role(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "ECS_TASK_EXECUTION_ROLE_NAME",
        required=required,
        help="ECS task and execution role name. Is not created automatically.",
    )


def _parser_add_service_sg_name(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "SERVICE_SG_NAME",
        required=required,
        help="Security group for service. Allows for substitution with {SERVICE_ID}. "
        "Is created if not already existent.",
    )


def _parser_add_task_sg_name(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "TASK_SG_NAME",
        required=required,
        help="Security group for task. Allows for substitution with {SERVICE_ID}. "
        "Is created if not already existent.",
    )


def _parser_add_database_sg_name(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "DATABASE_SG_NAME",
        required=required,
        help="Database security group name. See AWS documentation for more information. "
        "Database access is ignored if not provided.",
    )


def _parser_add_database_port(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "DATABASE_PORT",
        default=DEFAULT_DATAPASE_PORT,
        required=required,
        help=f"Database port. Defaults to `{DEFAULT_DATAPASE_PORT}`.",
    )


def _parser_add_wait_until_task_running(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "WAIT_UNTIL_TASK_RUNNING",
        default=False,
        env_func=get_environ_bool,
        action="store_true",
        required=required,
        help="Wait until the task is running.",
    )


def _parser_add_wait_until_log_message_matches_pattern(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "WAIT_UNTIL_LOG_MESSAGE_MATCHES_PATTERN",
        required=required,
        help="If provided the deployment polls the log messages for this pattern until a certain timeout.",
    )


def _parser_add_service_subnet(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "SERVICE_SUBNET",
        required=required,
        help="Service subnet ID. See AWS documentation for more information. "
        "Is not created automatically.",
    )


def _parser_add_task_subnet(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "TASK_SUBNET",
        required=required,
        help="Task subnet ID. See AWS documentation for more information. "
        "Is not created automatically.",
    )


def _parser_add_vpc_id(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "VPC_ID",
        required=required,
        help="VPC ID. See AWS documentation for more information. "
        "Is not created automatically.",
    )


def _parser_add_config_s3_mount_bucket(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "CONFIG_S3_MOUNT_BUCKET",
        required=required,
        help="S3 Bucket for container configuration.",
    )


def _parser_add_config_s3_mount_path_map(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "CONFIG_S3_MOUNT_PATH_MAP",
        required=required,
        help="Container path mapping for configuration mount.",
        type=_argparse_map_type,
        metavar="LOCAL_PATH1=CONTAINER_PATH1,LOCAL_PATH2=CONTAINER_PATH2,...",
        env_func=get_environ_map,
    )


def _parser_add_load_balancer(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "LOAD_BALANCER",
        default=False,
        env_func=get_environ_bool,
        action="store_true",
        required=required,
        help="Use load balancer for the service. `SERVICE_ID.DOMAIN` is used as host in the listener.",
    )


def _parser_add_load_balancer_name(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "LOAD_BALANCER_NAME",
        required=required,
        help="Name of the load balancer. Is created if not already existent.",
    )


def _parser_add_load_balancer_sg_name(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "LOAD_BALANCER_SG_NAME",
        required=required,
        help="Security group for load balancer. " "Is created if not already existent.",
    )


def _parser_add_load_balancer_subnets(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "LOAD_BALANCER_SUBNETS",
        required=required,
        env_func=get_environ_array,
        nargs=2,
        help="Load balancer subnet IDs. See AWS documentation for more information. "
        "Is not created automatically.",
    )


def _parser_add_load_balancer_tg_name(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "LOAD_BALANCER_SERVICE_TG_NAME",
        required=required,
        help="Load balancer target group name. This is the base target group name which "
        "is appended by a number suffix (`-1` and `-2`) for each of the two required "
        "target groups. See AWS documentation for more information. "
        "The target groups are created if not already existent.",
    )


def _parser_add_load_balancer_domain_name(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "LOAD_BALANCER_DOMAIN_NAME",
        required=required,
        help="Domain name for the load balancer. Used when the HTTPS listener for "
        "the load balancer has to be created.",
    )


def _parser_add_load_balancer_idle_timeout(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "LOAD_BALANCER_IDLE_TIMEOUT",
        required=required,
        help="The time, in seconds, that the connection is allowed to be idle "
        "(no data has been sent over the connection) before it is closed by the load balancer.",
    )


def _parser_depends_on(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "DEPENDS_ON",
        required=required,
        help="Service ID for which access needs to be granted.",
    )


def _parser_add_secrets_prefix(parser, required=False):
    _parser_add_default_env_arg(
        parser,
        "SECRETS_PREFIX",
        required=required,
        help="Prefix for secret names in secrets manager.",
    )


def _parser_create_service_add_common_arguments(parser):
    _parser_add_service_id(parser, required=True)
    _parser_add_environment(parser, required=True)
    _parser_add_cluster_name(parser, required=True)
    _parser_add_service_name(parser, required=True)
    _parser_add_service_sg_name(parser, required=True)
    _parser_add_service_discovery_namespace(parser, required=True)
    _parser_add_service_subnet(parser)
    _parser_add_vpc_id(parser)
    _parser_add_database_sg_name(parser)
    _parser_add_database_port(parser)
    _parser_add_config_s3_mount_bucket(parser)
    _parser_add_config_s3_mount_path_map(parser)
    _parser_add_load_balancer_name(parser)
    _parser_add_load_balancer_sg_name(parser)
    _parser_add_load_balancer_subnets(parser)
    _parser_add_load_balancer_tg_name(parser)
    _parser_add_load_balancer_domain_name(parser)
    _parser_add_load_balancer_idle_timeout(parser)
    _parser_depends_on(parser)


def main():
    parser = argparse.ArgumentParser()

    #
    # DEFAULT ARGUMENTS
    #
    parser.add_argument("--aws-access-key-id")
    parser.add_argument("--aws-secret-access-key")
    parser.add_argument("--aws-session-token")
    parser.add_argument("--region_name")
    parser.add_argument("--profile-name")

    _parser_add_default_env_arg(
        parser,
        "DRY_RUN",
        default=False,
        env_func=get_environ_bool,
        action="store_true",
    )
    _parser_add_default_env_arg(parser, "LOG_LEVEL", default="INFO")
    _parser_add_default_env_arg(
        parser, "TASK_DEFS_PATH", default=DEFAULT_TASK_DEFS_DIR_PATH
    )
    _parser_add_cluster_name(parser, required=True)
    _parser_add_ecs_task_execution_role(parser, required=True)
    _parser_add_secrets_prefix(parser, required=True)

    subparsers = parser.add_subparsers()

    #
    # RUN TASK ARGUMENTS
    #
    parser_run_task = subparsers.add_parser("run-task", help="Run ECS task.")
    parser_run_task.set_defaults(func=run_task_command)
    _parser_add_service_id(parser_run_task, required=True)
    _parser_add_environment(parser_run_task, required=True)
    _parser_add_cluster_name(parser_run_task, required=True)
    _parser_add_task_name(parser_run_task, required=True)
    _parser_add_task_sg_name(parser_run_task, required=True)
    _parser_add_task_subnet(parser_run_task, required=True)
    _parser_add_vpc_id(parser_run_task, required=True)
    _parser_add_database_sg_name(parser_run_task)
    _parser_add_database_port(parser_run_task)
    _parser_add_wait_until_task_running(parser_run_task)
    _parser_add_wait_until_log_message_matches_pattern(parser_run_task)

    #
    # DEPLOY ROLLING SERVICE ARGUMENTS
    #
    parser_deploy_rolling_service = subparsers.add_parser(
        "deploy-rolling", help="Deploy rolling ECS service."
    )
    parser_deploy_rolling_service.set_defaults(func=deploy_rolling_service_command)
    _parser_add_service_id(parser_deploy_rolling_service, required=True)
    _parser_add_environment(parser_deploy_rolling_service, required=True)
    _parser_add_cluster_name(parser_deploy_rolling_service, required=True)
    _parser_add_service_name(parser_deploy_rolling_service, required=True)
    _parser_add_config_s3_mount_bucket(parser_deploy_rolling_service)
    _parser_add_config_s3_mount_path_map(parser_deploy_rolling_service)

    #
    # DEPLOY BLUE GREEN SERVICE ARGUMENTS
    #
    parser_deploy_blue_green_service = subparsers.add_parser(
        "deploy-blue-green", help="Deploy blue green ECS service using AWS CodeDeploy."
    )
    parser_deploy_blue_green_service.set_defaults(
        func=deploy_blue_green_service_command
    )
    _parser_add_service_id(parser_deploy_blue_green_service, required=True)
    _parser_add_environment(parser_deploy_blue_green_service, required=True)
    _parser_add_service_name(parser_deploy_blue_green_service, required=True)
    _parser_add_code_deploy_app_name(parser_deploy_blue_green_service, required=True)
    _parser_add_deployment_group_name(parser_deploy_blue_green_service, required=True)
    _parser_add_config_s3_mount_bucket(parser_deploy_blue_green_service)
    _parser_add_config_s3_mount_path_map(parser_deploy_blue_green_service)

    #
    # DEPLOY CREATE ROLLING SERVICE ARGUMENTS
    #
    parser_create_rolling_background_service = subparsers.add_parser(
        "create-rolling-bg",
        help="Create ECS deployed service without up-front load balancer.",
    )
    parser_create_rolling_background_service.set_defaults(
        func=create_rolling_background_service_command
    )
    _parser_create_service_add_common_arguments(
        parser_create_rolling_background_service
    )
    _parser_add_load_balancer(parser_create_rolling_background_service)

    #
    # DEPLOY CREATE BLUE GREEN SERVICE ARGUMENTS
    #
    parser_create_blue_green_service = subparsers.add_parser(
        "create-blue-green",
        help="Create blue green deployed ECS service using AWS CodeDeploy.",
    )
    parser_create_blue_green_service.set_defaults(
        func=create_blue_green_service_command
    )
    _parser_create_service_add_common_arguments(parser_create_blue_green_service)
    _parser_add_code_deploy_app_name(parser_create_blue_green_service, required=True)
    _parser_add_deployment_group_name(parser_create_blue_green_service, required=True)

    _parser_add_default_env_arg(
        parser_create_blue_green_service,
        "CODE_DEPLOY_SERVICE_ROLE_NAME",
        required=True,
        help="CodeDeploy service role name. Is not created automatically.",
    )

    args = parser.parse_args()

    logging.basicConfig(level=args.log_level)
    logging.getLogger("botocore").setLevel(logging.WARNING)
    logging.getLogger("boto3").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)

    try:
        sys.exit(args.func(args))
    except ClientError as exc:
        logger.error(exc.response["Error"]["Message"])
        sys.exit(ERROR_BOTO_CLIENT_EXCEPTION)
    except EcsDeployException as exc:
        logger.error(exc)
        sys.exit(exc.error_code)


if __name__ == "__main__":
    main()
