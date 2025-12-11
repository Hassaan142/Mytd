# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

import argparse

import numpy as np
from django.core.management import BaseCommand
from PIL import Image, ImageDraw

from measuring.importing.argos import ArgosXmlConfigurationFileParser


class Command(BaseCommand):
    help = (
        "Extract snapshot from measurement file with counting lines sketched in."
        " Example: \n`./manage.py measurementfiledrawcountinglines -f snapshot.jpg -c"
        " configuration.xml -o snapshot_lines.jpg"
    )

    def add_arguments(self, parser):
        super().add_arguments(parser)

        # mandatory
        parser.add_argument(
            "-f",
            "--file",
            dest="file_in",
            required=True,
            type=argparse.FileType("rb"),
            help="Path to snapshot file.",
        )

        parser.add_argument(
            "-c",
            "--configuration",
            dest="configuration",
            required=True,
            type=argparse.FileType("rb"),
            help="Path to configuration.xml.",
        )

        parser.add_argument(
            "-o",
            "--output-file",
            dest="file_out",
            required=True,
            type=argparse.FileType("wb"),
            help="Path to output snapshot file.",
        )

    def _draw_counting_lines(self, im, port_lines, color="red"):
        draw = ImageDraw.Draw(im)
        for pl in port_lines:
            points = [
                tuple(p)
                for p in (np.array([(pl.x1, pl.y1), (pl.x2, pl.y2)]) * im.size).tolist()
            ]
            draw.line(points, fill=color, width=4)
            draw.text(points[0], pl.name, fill=color)
        return im

    def _draw_pedestrian_polygons(self, im, pedestrian_polygons):
        if pedestrian_polygons is None:
            return im
        for port_lines in pedestrian_polygons.values():
            self._draw_counting_lines(im, port_lines, "orange")
        return im

    def _create_image_with_counting_lines(self, file_out, snapshot_f, configuration):
        im = Image.open(snapshot_f)
        self._draw_counting_lines(im, configuration.lines)
        self._draw_pedestrian_polygons(im, configuration.pedestrian_polygons)
        im.save(file_out, format="jpeg", subsampling=0, quality=100)

    def handle(self, *args, **options):
        snapshot_f = options["file_in"]
        snapshot_out_f = options["file_out"]
        configuration_f = options["configuration"]
        self._create_image_with_counting_lines(
            snapshot_out_f,
            snapshot_f,
            ArgosXmlConfigurationFileParser.parse(
                configuration_f, configuration_f.name
            ),
        )
        snapshot_out_f.close()
        snapshot_f.close()
        configuration_f.close()
