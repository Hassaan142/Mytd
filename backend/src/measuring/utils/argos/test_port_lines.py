# -*- coding: utf-8 -*-
from django.test import TestCase

from measuring.utils.datastructures import MeasuringObjectMultiDirection
from measuring.importing.argos import ArgosPortLine
from measuring.importing.tests.port_lines import PORT_LINES_MAUSPFAD
from measuring.utils.argos.port_lines import ArgosPortLines


class ArgosPortLinesTest(TestCase):

    def setUp(self) -> None:
        self.mauspfad_port_lines = [ArgosPortLine(**pl) for pl in PORT_LINES_MAUSPFAD]

    def test_get_directions_from_port_lines(self):
        directions = ArgosPortLines.calculate_directions(self.mauspfad_port_lines)
        self.assertEqual(directions, [
            MeasuringObjectMultiDirection.SE,
            MeasuringObjectMultiDirection.NE,
            MeasuringObjectMultiDirection.N,
            MeasuringObjectMultiDirection.NW,
        ])

    def test_resolve_direction_conflicts(self):
        directions = [
            MeasuringObjectMultiDirection.W,
            MeasuringObjectMultiDirection.E,
            MeasuringObjectMultiDirection.NE,
            MeasuringObjectMultiDirection.S,
            MeasuringObjectMultiDirection.NE,
            MeasuringObjectMultiDirection.N,
            MeasuringObjectMultiDirection.W,
        ]

        resolved_directions = ArgosPortLines.resolve_direction_conflicts(directions, port_lines=[])
        self.assertEqual(resolved_directions, [
            MeasuringObjectMultiDirection.W,
            MeasuringObjectMultiDirection.E,
            MeasuringObjectMultiDirection.NE,
            MeasuringObjectMultiDirection.S,
            MeasuringObjectMultiDirection.SE,
            MeasuringObjectMultiDirection.N,
            MeasuringObjectMultiDirection.NW,
        ])

    def test_resolve_resolve_direction_conflicts_boundary(self):
        """ Testing with a duplicate NW which is the last direction (lies at the boundary)
        in the clockwise resolving array. """
        directions = [
            MeasuringObjectMultiDirection.NW,
            MeasuringObjectMultiDirection.NW,
            MeasuringObjectMultiDirection.E,
            MeasuringObjectMultiDirection.NW,
        ]

        resolved_directions = ArgosPortLines.resolve_direction_conflicts(directions, port_lines=[])
        self.assertEqual(resolved_directions, [
            MeasuringObjectMultiDirection.NW,
            MeasuringObjectMultiDirection.N,
            MeasuringObjectMultiDirection.E,
            MeasuringObjectMultiDirection.NE,
        ])