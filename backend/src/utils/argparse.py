# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import argparse
import collections

from django.contrib.gis.geos import Point


__all__ = ['CoordinatesType', 'ModelInstanceType', 'MappingType']


class CoordinatesType(object):

    def __call__(self, coordinates_text):
        coordinates_tuple = coordinates_text.split(',')
        try:
            return Point(float(coordinates_tuple[0]), float(coordinates_tuple[1]), srid=4326)
        except (ValueError, KeyError):
            raise argparse.ArgumentTypeError('Expected format "lat,lon".')


class ModelInstanceType(object):

    def __init__(self, model, field):
        self.model = model
        self.field = field

    def __call__(self, value):
        try:
            return self.model.objects.get(**{self.field: value})
        except self.model.DoesNotExist as exc:
            raise argparse.ArgumentTypeError(exc)


class MappingType(object):

    def __init__(self, item_type=None):
        assert isinstance(item_type, collections.abc.Sequence) and \
               not isinstance(item_type, str) and \
               len(item_type) == 2 and \
               all([isinstance(e, type) for e in item_type]), '`item_type` should be a tuple of `type` instances.'

        self.item_type = item_type

    def __str__(self):
        return ', '.join(self.item_type)

    def __call__(self, mapping_text):
        key_type, val_type = self.item_type or (str, str)
        try:
            k, v = mapping_text.split('=')
        except ValueError:
            if len(mapping_text.split('=')) == 0:
                raise argparse.ArgumentTypeError(
                    'Missing assignment operator "=" for "{}".'.format(mapping_text))
            raise argparse.ArgumentTypeError(
                'Assignment operator "=" occurs more than one time for "{}".'.format(mapping_text))
        try:
            return key_type(k), val_type(v)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(exc)
