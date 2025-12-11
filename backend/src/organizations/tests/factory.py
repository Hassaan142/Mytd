# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from datetime import datetime, timedelta

import factory
import pytz

from organizations.models import Distributor, Customer, Organization

__all__ = ['OrganizationFactory', 'CustomerFactory', 'DistributorFactory']


class OrganizationFactory(factory.DjangoModelFactory):
    class Meta:
        model = Organization

    name = factory.Maybe(
        factory.LazyAttribute(lambda o: o.role == Organization.ROLE_CUSTOMER),
        no_declaration=factory.Sequence(lambda n: 'Distributor{:04d}'.format(n)),
        yes_declaration=factory.Sequence(lambda n: 'Customer{:04d}'.format(n)),
    )
    master_data_id = factory.Maybe(
        factory.LazyAttribute(lambda o: o.role == Organization.ROLE_CUSTOMER),
        no_declaration=factory.Sequence(lambda n: 'DIST{:04d}'.format(n)),
        yes_declaration=factory.Sequence(lambda n: 'CUST{:04d}'.format(n)),
    )
    parent_distributor = factory.Maybe(
        factory.LazyAttribute(lambda o: o.role == Organization.ROLE_CUSTOMER),
        no_declaration=None,
        yes_declaration=factory.SubFactory(
            'organizations.tests.factory.DistributorFactory', role=Organization.ROLE_DISTRIBUTOR)
    )


class DistributorFactory(OrganizationFactory):
    class Meta:
        model = Distributor

    role = Organization.ROLE_DISTRIBUTOR


class CustomerFactory(OrganizationFactory):
    class Meta:
        model = Customer

    role = Organization.ROLE_CUSTOMER
