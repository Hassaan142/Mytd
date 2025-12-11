# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import datetime

import factory

from accounts.tests.factory import CustomerUserFactory
from reporting.models import PdfReport, XlsReport

__all__ = ['PdfReportFactory', 'XlsReportFactory']


class ReportFactory(factory.DjangoModelFactory):
    creator = factory.SubFactory(CustomerUserFactory)
    owner = factory.SelfAttribute('creator.organization')
    # TODO: report is tight to ArgosMeasurement. Maybe introduce new ARGOS report subclass?
    measurement = factory.SubFactory(
        'measuring.tests.factory.ArgosMeasurementFactory',
        creator=factory.SelfAttribute('..creator'),
        owner=factory.SelfAttribute('..owner')
    )
    config_timezone = factory.SelfAttribute('owner.timezone')
    config_start_date = factory.SelfAttribute('measurement.data_start')
    config_end_date = factory.SelfAttribute('measurement.data_end')
    config_start_time = datetime.time.min
    config_end_time = datetime.time.max
    config_time_interval = datetime.timedelta(hours=1)
    config_weekdays = PdfReport.REPORT_WEEKDAY_ALL
    site_name = factory.Maybe(
        'measurement.measuring_site',
        no_declaration='No Site',
        yes_declaration=factory.SelfAttribute('measurement.measuring_site.name')
    )
    site_description = 'Some description text',
    author_institution = factory.SelfAttribute('owner.name')
    author_department = factory.SelfAttribute('owner.unit')
    author_street = factory.SelfAttribute('owner.address_street')
    author_postal_code = factory.SelfAttribute('owner.address_postal_code')
    author_city = factory.SelfAttribute('owner.address_city')
    author_country = factory.SelfAttribute('owner.address_country_code')
    author_phone = factory.SelfAttribute('owner.phone')
    author_email = factory.SelfAttribute('creator.email')


class PdfReportFactory(ReportFactory):
    class Meta:
        model = PdfReport


class XlsReportFactory(ReportFactory):
    class Meta:
        model = XlsReport




