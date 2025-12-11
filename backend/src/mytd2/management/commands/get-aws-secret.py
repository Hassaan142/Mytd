# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from botocore.exceptions import NoCredentialsError, ClientError
from django.core.management import BaseCommand, CommandError

from utils.aws.credentials import aws_secrets_manager_get_secret


class Command(BaseCommand):
    help = 'Get secret from AWS Secrets Manager and write to environment variable.'
    requires_migrations_checks = False
    requires_system_checks = []

    def add_arguments(self, parser):
        # mandatory parameter secret id
        parser.add_argument(
            '-s', '--secret-id',
            dest='secret_id',
            required=True,
            type=str,
            help='Secret Id.',
        )

        # optional parameters
        parser.add_argument(
            '--aws-access-key-id',
            dest='aws_access_key_id',
            type=str,
            default=None,
            help='AWS access key ID.'
        )

        parser.add_argument(
            '--aws-secret-access-key',
            dest='aws_secret_access_key',
            type=str,
            default=None,
            help='AWS secret access key.'
        )

        parser.add_argument(
            '-r', '--region',
            dest='region',
            type=str,
            default=None,
            help='AWS region.'
        )

        parser.add_argument(
            '-o', '--output-file',
            dest='output_file',
            type=str,
            help='Write credentials to output file.'
        )

    def handle(self, *args, **options):
        try:
            result = aws_secrets_manager_get_secret(
                options['secret_id'],
                aws_access_key_id=options['aws_access_key_id'] or None,
                aws_secret_access_key=options['aws_secret_access_key'] or None,
                region=options['region']
            )
        except (ClientError, NoCredentialsError) as exc:
            raise CommandError('get-aws-secret: {}'.format(exc))
        else:
            if not options['output_file']:
                return result

            with open(options['output_file'], 'w') as f:
                f.write(result)









