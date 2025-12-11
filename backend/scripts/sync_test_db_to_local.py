#!/usr/bin/env python3
import os
import time
import boto3
import datetime
import argparse
import subprocess

from botocore.exceptions import WaiterError, ClientError
from fabric import Connection
from os.path import dirname, abspath

INSTANCE_USER = "ec2-user"
DOCKER_DB_CONTAINER_DATA_PATH = "/data"
CONTAINER_NAME = "my-db-1"

MYTD2_PROJECT_DIR = dirname(dirname(dirname(abspath(__file__))))
LOCAL_DATA_PATH = os.path.join(MYTD2_PROJECT_DIR, "data")


def get_ssm_parameter(session):
    parameter_path = "/mytd2/config/stacks/ec2_test/instance_id"
    ssm_client = session.client('ssm')

    try:
        response = ssm_client.get_parameter(
            Name=parameter_path,
            WithDecryption=False
        )
        return response['Parameter']['Value']
    except ClientError as e:
        print(f"Error fetching parameter: {e}")
        return None


def get_instance_state(instance_id, session):
    ec2 = session.resource("ec2")
    instance = ec2.Instance(instance_id)
    instance.load()
    return instance.state['Name']


def start_ec2_instance(instance_id, session):
    ec2 = session.resource("ec2")
    instance = ec2.Instance(instance_id)
    initial_state = get_instance_state(instance_id, session)

    if initial_state != 'running':
        instance.start()
        print("Starting EC2 instance...")
        try:
            instance.wait_until_running()
        except WaiterError:
            print("Error: Failed to start EC2 instance. Exiting...")
            exit(1)
        instance.load()
    else:
        print("EC2 instance is already running.")

    return instance.public_ip_address, initial_state


def perform_postgres_dump_aws(public_ip: str, key_filename: str) -> str:
    print("Waiting for SSH connection...")
    while True:
        try:
            with Connection(
                    host=public_ip,
                    user=INSTANCE_USER,
                    connect_kwargs={"key_filename": key_filename}
            ) as conn:
                break
        except Exception as e:
            print("SSH connection not yet available. Retrying in 5 seconds...")
            time.sleep(5)

    with Connection(
            host=public_ip,
            user=INSTANCE_USER,
            connect_kwargs={"key_filename": key_filename}
    ) as conn:
        print("Waiting for Docker container to be ready...")
        while True:
            result = conn.run(f"docker inspect -f '{{{{.State.Running}}}}' {CONTAINER_NAME}", hide=True)
            if result.stdout.strip() == "true":
                print("Docker container is running.")
                break
            else:
                print("Docker container is not yet ready. Retrying in 5 seconds...")
                time.sleep(5)

        print("Performing PostgreSQL data-only dump on AWS PostgreSQL container...")
        dump_file_name = f"postgres_data_dump_{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}.dump"
        remote_dump_file_path = f"/tmp/{dump_file_name}"

        conn.run(
            f"docker exec {CONTAINER_NAME} pg_dump -U postgres -d postgres --data-only --disable-triggers -F c -f "
            f"{remote_dump_file_path}"
        )
        conn.run(f"docker cp {CONTAINER_NAME}:{remote_dump_file_path} {remote_dump_file_path}")
        local_dump_file_path = os.path.join(LOCAL_DATA_PATH, dump_file_name)

        print("Downloading dump file to local machine...")
        conn.get(remote=remote_dump_file_path, local=local_dump_file_path)

        print("Dump file downloaded successfully!")
        print("Deleting dump file from remote machine...")
        conn.run(f"rm {remote_dump_file_path}")

        print("Dump file deleted from remote machine!")
        return dump_file_name


def import_dump_to_local_postgres_container(dump_file_name: str):
    docker_compose_path = os.path.join(MYTD2_PROJECT_DIR, "docker-compose.yml")
    docker_compose_command_tokens = [
        "docker",
        "compose",
    ]
    if os.path.isfile(docker_compose_path):
        docker_compose_command_tokens += ["-f", docker_compose_path]

    print("Restoring data-only dump file into local PostgreSQL container...")
    subprocess.run(
        docker_compose_command_tokens
        + [
            "exec",
            "db",
            "pg_restore",
            "-U",
            "postgres",
            "-d",
            "postgres",
            "-F",
            "c",
            f"{os.path.join(DOCKER_DB_CONTAINER_DATA_PATH, dump_file_name)}",
        ]
    )

    print("Database dump is executed!")


def stop_ec2_instance(instance_id, session):
    ec2 = session.resource("ec2")
    instance = ec2.Instance(instance_id)
    instance.stop()
    print("Stopping EC2 instance...")
    try:
        instance.wait_until_stopped()
    except WaiterError:
        print("Error: Failed to stop EC2 instance. Exiting...")
        exit(1)

    print("EC2 instance stopped successfully!")


def main():
    parser = argparse.ArgumentParser(
        description="Perform PostgreSQL data-only dump from AWS PostgreSQL container and import into local PostgreSQL container"
    )
    parser.add_argument("--keyfile", help="Path to SSH key file", required=True)
    parser.add_argument(
        "--keep-instance",
        action="store_true",
        help="Keep EC2 instance running after dump",
    )
    parser.add_argument(
        "--aws-profile",
        help="AWS profile name to use for boto3 session",
        default=None
    )

    parser.add_argument(
        "--aws-region",
        help="AWS region name to use for boto3 session",
        default="eu-central-1"
    )

    args = parser.parse_args()

    if args.aws_profile:
        session = boto3.Session(profile_name=args.aws_profile, region_name=args.aws_region)
    else:
        session = boto3.Session(region_name=args.aws_region)

    instance_id = get_ssm_parameter(session)

    public_ip, initial_state = start_ec2_instance(instance_id, session)
    dump_file_name = perform_postgres_dump_aws(public_ip, args.keyfile)
    import_dump_to_local_postgres_container(dump_file_name)

    if initial_state == 'stopped' and not args.keep_instance:
        stop_ec2_instance(instance_id, session)


if __name__ == "__main__":
    main()
