# -*- coding: utf-8 -*-
from __future__ import annotations

import os
from django.contrib.auth import get_user_model
from django.core import management
from django.core.management import BaseCommand, CommandError

from measuring.models import MeasuringSite
from utils.argparse import ModelInstanceType


class Command(BaseCommand):
    help = "Import multiple ARGOS measurement files from path."

    def add_arguments(self, parser):
        # mandatory
        parser.add_argument(
            "-p",
            "--path",
            dest="path",
            required=True,
            type=str,
            help="Path to ARGOS measurement files.",
        )
        # optional
        parser.add_argument(
            "-s",
            "--measuring-site",
            dest="measuring_site",
            type=ModelInstanceType(model=MeasuringSite, field="id"),
            metavar="ID",
            help="Measuring site to where the new measurements should be imported.",
        )
        parser.add_argument(
            "-r",
            "--recursive",
            dest="recursive",
            action="store_false",
            help="Search ARGOS measurement files recursively in path.",
        )

        group_creator = parser.add_mutually_exclusive_group()
        group_creator.add_argument(
            "--creator",
            dest="creator",
            required=False,
            type=ModelInstanceType(model=get_user_model(), field="id"),
            metavar="ID",
            help="User Id for measurement creator.",
        )
        group_creator.add_argument(
            "--creator-email",
            dest="creator",
            required=False,
            type=ModelInstanceType(model=get_user_model(), field="email"),
            metavar="EMAIL",
            help="User eMail for measurement creator.",
        )

        group_owner = parser.add_mutually_exclusive_group()
        group_owner.add_argument(
            "--owner",
            dest="owner",
            required=False,
            type=ModelInstanceType(model=get_user_model(), field="id"),
            metavar="ID",
            help="User Id for measurement owner.",
        )
        group_owner.add_argument(
            "--owner-email",
            dest="owner",
            required=False,
            type=ModelInstanceType(model=get_user_model(), field="email"),
            metavar="EMAIL",
            help="User eMail for measurement owner.",
        )

    def handle_file(self, f_path, **options):
        try:
            management.call_command(
                "importargosmeasurementfile", "--file", f_path, **options
            )
        except CommandError as exc:
            self.stdout.write(self.style.ERROR(str(exc)))

    def handle(self, *args, **options):
        path = options.pop("path")
        if not os.path.isdir(path):
            raise CommandError(f"`{path}` is not a directory.")

        recursive = options.pop("recursive")
        for root, dirs, files in os.walk(path):
            for f_name in files:
                if not f_name.endswith(".argos"):
                    continue

                f_path = os.path.join(root, f_name)
                self.stdout.write(f"Found `{f_path}`. Trying to import...")
                self.handle_file(f_path, **options)

            if not recursive:
                break
