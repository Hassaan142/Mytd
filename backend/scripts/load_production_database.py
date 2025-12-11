#!/usr/bin/env python3
import argparse
import datetime
import os
import subprocess
import time
from os.path import abspath, dirname

import boto3
from botocore.exceptions import WaiterError
from fabric import Connection

# ACCESS_KEY = "your_access_key"
# SECRET_KEY = "your_secret_key"
# REGION = "your_region"
INSTANCE_ID = "i-0f0fbaeb006c3f0e1"
INSTANCE_USER = "ubuntu"

DUMP_FILE_NAME = "mytd2_prod_{date}.tar"
LOCAL_BACKUP_DUMP_FILE_NAME = "mytd2_local_{date}.tar"

DUMP_COMMAND = (
    "pg_dump -Fc -Z 6 -h mytd2.cipekqv3fxgp.eu-central-1.rds.amazonaws.com "
    "-d mytd2 -U datacollect -p 5432 -W > {file_name}"
)

MYTD2_PROJECT_DIR = dirname(dirname(dirname(abspath(__file__))))

LOCAL_DATA_PATH = f"{MYTD2_PROJECT_DIR}/data/"
DOCKER_DB_CONTAINER_DATA_PATH = "/data"

DOCKER_COMPOSE_COMMAND_TOKENS = [
    "docker",
    "compose",
    "-f",
    os.path.join(MYTD2_PROJECT_DIR, "docker-compose.yml"),
]


def start_ec2_instance():
    # Start EC2 instance
    ec2 = boto3.resource(
        "ec2",
        # region_name=REGION,
        # aws_access_key_id=ACCESS_KEY,
        # aws_secret_access_key=SECRET_KEY,
    )
    instance = ec2.Instance(INSTANCE_ID)
    instance.start()

    # Wait for the instance to be in running state
    print("Starting EC2 instance...")
    try:
        instance.wait_until_running()
    except WaiterError:
        print("Error: Failed to start EC2 instance. Exiting...")
        exit(1)

    # Get the public IP address of the instance
    instance.load()
    return instance.public_ip_address


def perform_postgres_dump(
    public_ip: str, key_filename: str, dump_file_name: str = None
) -> str:
    # Wait for SSH connection to be available
    print("Waiting for SSH connection...")
    while True:
        try:
            with Connection(
                host=public_ip,
                user=INSTANCE_USER,
                connect_kwargs={"key_filename": key_filename},
            ) as conn:
                break
        except Exception:
            print("SSH connection not yet available. Retrying in 5 seconds...")
            time.sleep(5)

    # Execute PostgreSQL dump command on the remote instance
    # password = getpass.getpass("Enter PostreSQL password:")
    print("Performing PostgreSQL dump...")
    file_name = dump_file_name or DUMP_FILE_NAME.format(
        date=datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    )
    conn.run(DUMP_COMMAND.format(file_name=file_name))

    # Download the dump file to the local machine
    print("Downloading dump file to local machine...")
    conn.get(remote=file_name, local=os.path.join(LOCAL_DATA_PATH, file_name))

    print("Dump file downloaded successfully!")
    return file_name


def import_dump_to_postgres_container(dump_file_name: str, backup: bool = False):
    cmd_tokens = DOCKER_COMPOSE_COMMAND_TOKENS
    docker_compose_override_path = os.path.join(
        MYTD2_PROJECT_DIR, "docker-compose.override.yml"
    )
    if os.path.isfile(docker_compose_override_path):
        cmd_tokens += ["-f", docker_compose_override_path]

    # Stop existing Docker containers
    print("Stopping Docker containers...")
    subprocess.run(cmd_tokens + ["down"])

    # Start PostgreSQL container
    print("Starting PostgreSQL container...")
    subprocess.run(cmd_tokens + ["up", "-d", "db"])

    # Wait for the PostgreSQL container to be ready
    print("Waiting for PostgreSQL container to be ready...")
    time.sleep(5)

    # Execute commands inside the PostgreSQL container
    print("Executing commands inside the PostgreSQL container...")

    if backup:
        file_name = LOCAL_BACKUP_DUMP_FILE_NAME.format(
            date=datetime.datetime.now().strftime("%Y%m%d%H%M%S")
        )
        subprocess.run(
            cmd_tokens
            + [
                "exec",
                "db",
                "/bin/bash",
                "-c",
                (
                    "pg_dump -Fc -Z 6 -U postgres -d postgres >"
                    f" {os.path.join(DOCKER_DB_CONTAINER_DATA_PATH, file_name)}"
                ),
            ]
        )

    subprocess.run(
        cmd_tokens
        + [
            "exec",
            "db",
            "/bin/bash",
            "-c",
            (
                'psql -U postgres -d template_postgis -c "DROP DATABASE IF EXISTS'
                ' postgres;"'
            ),
        ]
    )
    subprocess.run(
        cmd_tokens
        + [
            "exec",
            "db",
            "/bin/bash",
            "-c",
            'psql -U postgres -d template_postgis -c "CREATE DATABASE postgres;"',
        ]
    )
    subprocess.run(
        cmd_tokens
        + [
            "exec",
            "db",
            "/bin/bash",
            "-c",
            (
                "pg_restore -c -U postgres -d postgres -v "
                f"{os.path.join(DOCKER_DB_CONTAINER_DATA_PATH, dump_file_name)} -W"
            ),
        ]
    )

    print("Database dump imported successfully!")


def stop_ec2_instance():
    # Stop EC2 instance
    ec2 = boto3.resource(
        "ec2",
        # region_name=REGION,
        # aws_access_key_id=ACCESS_KEY,
        # aws_secret_access_key=SECRET_KEY,
    )
    instance = ec2.Instance(INSTANCE_ID)
    instance.stop()

    # Wait for the instance to be in stopped state
    print("Stopping EC2 instance...")
    try:
        instance.wait_until_stopped()
    except WaiterError:
        print("Error: Failed to stop EC2 instance. Exiting...")
        exit(1)

    print("EC2 instance stopped successfully!")


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Perform PostgreSQL dump from EC2 instance and import into Dockerized"
            " PostgreSQL"
        )
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Create the parser for the 'all' command
    parser_all = subparsers.add_parser("all", help="Run all steps")
    parser_all.add_argument("--keyfile", help="Path to SSH key file", required=True)
    parser_all.add_argument(
        "--keep-instance",
        action="store_true",
        help="Keep EC2 instance running after dump",
    )
    parser_all.add_argument(
        "--backup",
        action="store_true",
        help="Backup local database",
    )

    # Create the parser for the 'download' command
    parser_download = subparsers.add_parser("download", help="Download the dump file")
    parser_download.add_argument(
        "--keyfile", help="Path to SSH key file", required=True
    )
    parser_download.add_argument(
        "-f --file", help="Name of the dump file", required=True
    )
    parser_download.add_argument(
        "--keep-instance",
        action="store_true",
        help="Keep EC2 instance running after dump",
    )

    # Create the parser for the 'import' command
    parser_import = subparsers.add_parser("import", help="Import the dump file")
    parser_import.add_argument(
        "-f", "--file", help="Name of the dump file", required=True
    )
    parser_import.add_argument(
        "--backup",
        action="store_true",
        help="Backup local database",
    )

    args = parser.parse_args()
    dump_file_name = getattr(args, "file", None)

    # Perform PostgreSQL dump and download if 'all' or 'download' command is selected
    if args.command in ("all", "download"):
        # Start EC2 instance
        public_ip = start_ec2_instance()
        dump_file_name = perform_postgres_dump(public_ip, args.keyfile, dump_file_name)

    # Import dump to PostgreSQL container if 'all' or 'import' command is selected
    if args.command in ("all", "import"):
        import_dump_to_postgres_container(dump_file_name, args.backup)

    # Stop EC2 instance if 'all' command is selected and --keep-instance is not provided
    if args.command in ("all", "download") and not args.keep_instance:
        stop_ec2_instance()


if __name__ == "__main__":
    main()
