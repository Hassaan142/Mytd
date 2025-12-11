# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import sys

from django.core.management import BaseCommand, CommandError

from measuring.models import MeasuringInstrument, ArgosInstrumentStatus, ArgosInstrumentConfiguration


class Command(BaseCommand):
    help = 'Create encrypted ARGOS config file.'

    def add_arguments(self, parser):
        super().add_arguments(parser)

        # mandatory
        parser.add_argument(
            '-s', '--serial',
            required=True,
            type=str,
            help='Serial number of the ARGOS device.',
        )

        # optional
        parser.add_argument(
            '-u', '--gui-username',
            type=str,
            default=ArgosInstrumentStatus.default_gui_username,
            help='Username for ARGOS GUI.',
        )
        parser.add_argument(
            '-p', '--gui-password',
            type=str,
            default=ArgosInstrumentStatus.default_gui_password,
            help='Password for ARGOS GUI.',
        )
        parser.add_argument(
            '-n', '--gui-customer-name',
            type=str,
            default=ArgosInstrumentStatus.default_gui_customer_name,
            help='Customer information for ARGOS GUI.',
        )
        parser.add_argument(
            '-d', '--gui-customer-description',
            type=str,
            default=ArgosInstrumentStatus.default_gui_customer_description,
            help='Customer description for ARGOS GUI.',
        )

    def handle(self, serial, *args, **options):
        try:
            measuring_instrument = MeasuringInstrument.objects.get(
                serial=serial, instrument_type='argos')
            config = ArgosInstrumentConfiguration(
                measuring_instrument=measuring_instrument,
                gui_username=options['gui_username'],
                gui_password=options['gui_password'],
                gui_customer_name=options['gui_customer_name'],
                gui_customer_description=options['gui_customer_description'],
            )
            encrypted_config = config.to_json()
            f = sys.stdout
            f.write(encrypted_config)
        except Exception as exc:
            raise CommandError(exc)

