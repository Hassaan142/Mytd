# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import argparse
import os
from abc import ABCMeta, abstractmethod
from functools import lru_cache
from json import JSONDecodeError

import requests
from django.contrib.auth import get_user_model
from django.contrib.gis.geos import Point
from django.core.files import File
from django.core.management import BaseCommand, CommandError
from django.db import transaction

from measuring.utils.datastructures import MeasuringObjectMultiDirection
from measuring.models import MeasuringInstrument, MeasuringSite, ArgosMeasurement, MeasurementDataSet
from organizations.utils import get_default_distributor
from utils.argparse import MappingType, CoordinatesType, ModelInstanceType


__all__ = ['ImportMeasurementCommand']


@lru_cache
def obtain_coordinates_from_ip_service():
    try:
        r = requests.get('http://ipinfo.io')
        r.raise_for_status()
    except requests.exceptions.Timeout:
        raise CommandError(
            'Can not obtain coordinates from IP service (reason: timeout). '
            'Please set coordinates by yourself or provide a measuring site instance.'
        )
    except requests.exceptions.TooManyRedirects:
        raise CommandError(
            'Can not obtain coordinates from IP service (reason: bad url). '
            'Please set coordinates by yourself or provide a measuring site instance.'
        )
    except requests.exceptions.RequestException as exc:
        raise CommandError(
            f'Can not obtain coordinates from IP service (reason: {exc}). '
            'Please set coordinates by yourself or provide a measuring site instance.'
        )

    try:
        coordinates_tuple = r.json().get('loc', None).split(',')
    except (JSONDecodeError, UnicodeDecodeError):
        raise CommandError(
            'Can not obtain coordinates from IP service (reason: can not parse response). '
            'Please set coordinates by yourself or provide a measuring site instance.'
        )

    return Point(float(coordinates_tuple[0]), float(coordinates_tuple[1]), srid=4326)


class ImportMeasurementCommand(BaseCommand, metaclass=ABCMeta):

    @abstractmethod
    def create_data_set(
            self, measurement, directions, measuring_instrument,
            snapshot, *args, **options):
        """ handle measurement import """

    def add_arguments(self, parser):

        site_or_coordinates_group = parser.add_mutually_exclusive_group()
        site_or_coordinates_group.add_argument(
            '-s', '--measuring-site',
            dest='measuring_site',
            type=ModelInstanceType(
                model=MeasuringSite,
                field='id'
            ),
            metavar='ID',
            help='Measuring site for the newly created measurement. Created from coordinates if not provided.',
        )
        site_or_coordinates_group.add_argument(
            '--coordinates',
            dest='coordinates',
            type=CoordinatesType(),
            metavar='POINT',
            help='Latitude and longitude for measurement. Taken from `measuring_site` if not provided. '
                 'If `measuring_site` does not exist obtained from IP service.',
        )

        parser.add_argument(
            '--directions',
            required=False,
            nargs='+',
            type=MeasuringObjectMultiDirection,
            metavar='N|W|S|E|NW|NE|SW|SE',
            help='Measurement directions, e.g. `N S E W SE`.',
        )

        parser.add_argument(
            '--direction-names',
            required=False,
            nargs='+',
            type=MappingType(item_type=(MeasuringObjectMultiDirection, str)),
            metavar='N|W|S|E|NW|NE|SW|SE=NAME',
            help='Measurement direction names, e.g. `N=Main E=Fifth SW=Park...`.',
        )

        group_creator = parser.add_mutually_exclusive_group()
        group_creator.add_argument(
            '--creator',
            dest='creator',
            required=False,
            type=ModelInstanceType(
                model=get_user_model(),
                field='id'
            ),
            metavar='ID',
            help='User Id for measurement creator.',
        )
        group_creator.add_argument(
            '--creator-email',
            dest='creator',
            required=False,
            type=ModelInstanceType(
                model=get_user_model(),
                field='email'
            ),
            metavar='EMAIL',
            help='User eMail for measurement creator.',
        )

        group_owner = parser.add_mutually_exclusive_group()
        group_owner.add_argument(
            '--owner',
            dest='owner',
            required=False,
            type=ModelInstanceType(
                model=get_user_model(),
                field='id'
            ),
            metavar='ID',
            help='User Id for measurement owner.',
        )
        group_owner.add_argument(
            '--owner-email',
            dest='owner',
            required=False,
            type=ModelInstanceType(
                model=get_user_model(),
                field='email'
            ),
            metavar='EMAIL',
            help='User eMail for measurement owner.',
        )

        group_instrument = parser.add_mutually_exclusive_group()
        group_instrument.add_argument(
            '--instrument',
            dest='measuring_instrument',
            required=False,
            type=ModelInstanceType(
                model=MeasuringInstrument,
                field='id'
            ),
            metavar='ID',
            help='Measuring instrument Id for measurement.',
        )
        group_instrument.add_argument(
            '--instrument-serial',
            dest='measuring_instrument',
            required=False,
            type=ModelInstanceType(
                model=MeasuringInstrument,
                field='serial'
            ),
            metavar='SERIAL',
            help='Measuring instrument serial for measurement.',
        )

        parser.add_argument(
            '--download-static-map',
            action='store_true',
            default=False,
            help='Immediately download static map.',
        )

        parser.add_argument(
            '--snapshot',
            dest='snapshot',
            required=False,
            type=argparse.FileType('rb'),
            metavar='FILE',
            help='Path to measurement snapshot file.',
        )

        parser.add_argument(
            '--measuring-site-name',
            required=False,
            metavar='NAME',
            help='Measuring site name.',
        )

    @transaction.atomic
    def handle(self, *args, **options):
        creator = options.get('creator', None)
        owner = options.get('owner', None)
        measuring_site = options.get('measuring_site', None)
        if creator is None and owner is None and measuring_site is None:
            owner = get_default_distributor()

        coordinates = options.get('coordinates', None)
        if coordinates is None and measuring_site is None:
            coordinates = obtain_coordinates_from_ip_service()

        direction_names = options.get('direction_names')
        direction_names = dict(direction_names) if direction_names else None

        snapshot = options.pop('snapshot', None)
        if snapshot:
            snapshot = File(snapshot, name=os.path.basename(snapshot.name))

        measurement = ArgosMeasurement.objects.create(
            creator=creator,
            owner=owner,
            measuring_site=measuring_site,
            coordinates=coordinates,
            direction_names=direction_names,
            measuring_site_kwargs={
                'name': options.get('measuring_site_name'),
                'download_static_map': options.get('download_static_map')
            }
        )
        data_set = self.create_data_set(
            measurement=measurement,
            snapshot=snapshot,
            *args, **options
        )
        assert data_set is not None, \
            f'`handle_import` should return a `{MeasurementDataSet.__class__.__name__}` instance.'

        n_records = measurement.data.count()
        measuring_site = measurement.measuring_site
        owner = measurement.owner

        self.stdout.writelines([
            self.style.SUCCESS('Successfully imported {} data {}.'.format(
                n_records, 'records' if n_records != 1 else 'record')),
            'Measurement: "{}" (ID: {})'.format(measurement, measurement.id),
            'Measuring site: "{}" (ID: {})'.format(measuring_site, measuring_site.id),
            'Owner: "{}" (ID: {})'.format(owner, owner.id),
        ])