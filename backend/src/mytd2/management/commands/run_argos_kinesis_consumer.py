# -*- coding: utf-8 -*-
"""
python manage.py run_argos_kinesis_consumer
"""
from __future__ import annotations

import os
import platform
import subprocess
import sys
from pathlib import Path
from string import Template

import amazon_kclpy
from django.conf import settings
from django.core.management import BaseCommand, CommandError


class Command(BaseCommand):
    template_string: str

    def _load_template(self):
        with open(
            os.path.join(
                settings.BASE_DIR,
                "mytd2/argos_kinesis_output_consumer/consumer_base.properties",
            ),
            "r",
        ) as template_file:
            # Always initiate the worker with one day before today
            template_lines = template_file.readlines()
            self.template_string = "\n".join(
                [
                    line.strip()
                    for line in template_lines
                    if line.strip() and not line.strip().startswith("#")
                ]
            )

    def add_arguments(self, parser):
        parser.add_argument(
            "--log",
            action="store",
            dest="log_filename",
            help="Optional: specify a file to log output",
        )

    def handle(self, *args, **options):
        self._load_template()
        final_template = Template(self.template_string)
        application_name = settings.AKC_APPLICATION_NAME
        stream_name = settings.AKC_STREAM_NAME
        region_name = settings.AKC_AWS_REGION_NAME
        command = (
            "/usr/local/bin/python -m"
            " argos_kinesis_output_consumer.run_record_processor"
        )
        command_args = sys.argv[2:]
        command_args.append("--suppress-output")
        if command_args:
            command += f" {' '.join(command_args)}"

        if not application_name:
            raise CommandError(
                "Application name cannot be empty. Define AKC_APPLICATION_NAME"
                " environment variable"
            )
        if not stream_name:
            raise CommandError(
                "Stream name cannot be empty. Define AKC_STREAM_NAME environment"
                " variable"
            )
        if not region_name:
            raise CommandError(
                "Region name cannot be empty. Define REGION_NAME environment variable"
            )

        properties_content = final_template.substitute(
            application_name=application_name,
            executable_command=command,
            stream_name=stream_name,
            python_version=platform.python_version(),
            region_name=region_name,
            awsEndpointConfig=(
                f"kinesisEndpoint = {settings.AKC_CUSTOM_AWS_ENDPOINT}\n"
                f"dynamoDBEndpoint = {settings.AKC_CUSTOM_AWS_ENDPOINT}"
                if settings.AKC_USE_CUSTOM_ENDPOINT_URL
                else ""
            ),
        )

        with open(
            os.path.join(
                settings.RUNTIME_HELPERS_DIR, "argos_kinesis_consumer.properties"
            ),
            "w",
        ) as file:
            file.write(properties_content)

        daemon_command = [
            "java",
            "-cp",
            str(Path(amazon_kclpy.__file__).parent / "jars" / "*"),
            "software.amazon.kinesis.multilang.MultiLangDaemon",
            "--properties-file",
            os.path.join(
                settings.RUNTIME_HELPERS_DIR, "argos_kinesis_consumer.properties"
            ),
        ]

        # TODO: Add a polling wait to ensure that the Kinesis streams are present

        try:
            subprocess.run(daemon_command)
        except KeyboardInterrupt:
            raise CommandError("Interrupted by user. Cleaning up...")

        except subprocess.SubprocessError as e:
            raise CommandError(e) from e
