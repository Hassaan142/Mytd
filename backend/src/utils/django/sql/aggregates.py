# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import collections

import typing
from django.contrib.postgres.fields import ArrayField
from django.db.models import Aggregate, FloatField, IntegerField, Field
from django.db.models.expressions import BaseExpression


class Percentile(Aggregate):
    """
    Based on: http://django-postgres-stats.readthedocs.io/en/latest/_modules/postgres_stats/aggregates.html

    Accepts a numerical field or expression and a list of fractions and
    returns values for each fraction given corresponding to that fraction in
    that expression.

    If *continuous* is True (the default), the value will be interpolated
    between adjacent values if needed. Otherwise, the value will be the first
    input value whose position in the ordering equals or exceeds the
    specified fraction.

    Usage example::

        from django.contrib.postgres.fields import ArrayField

        numbers = [31, 83, 237, 250, 305, 314, 439, 500, 520, 526, 527, 533,
                   540, 612, 831, 854, 857, 904, 928, 973]
        for n in numbers:
            Number.objects.create(n=n)

        results = Number.objects.all().aggregate(
            median=Percentile('n', 0.5))
        assert results['median'] == 526.5

        results = Number.objects.all().aggregate(
            quartiles=Percentile('n', [0.25, 0.5, 0.75]))
        assert results['quartiles'] == [311.75, 526.5, 836.75]

        results = Number.objects.all().aggregate(
            quartiles=Percentile('n', [0.25, 0.5, 0.75],
                                 continuous=False))
        assert results['quartiles'] == [305, 526, 831]
    """

    function = None
    name = "percentile"
    template = "%(function)s(%(percentiles)s) WITHIN GROUP (ORDER BY %(" \
               "expressions)s)"

    def __init__(
            self, expression: typing.Union[str, BaseExpression],
            percentiles: typing.Union[float, typing.Sequence[float]],
            continuous: typing.Optional[bool] = True,
            output_field: typing.Optional[Field] = None,
            **extra):

        self._percentiles = percentiles
        self._continuous = continuous

        if continuous:
            extra['function'] = 'PERCENTILE_CONT'
            default_output_field = FloatField()
        else:
            extra['function'] = 'PERCENTILE_DISC'
            default_output_field = IntegerField()

        if isinstance(percentiles, collections.abc.Sequence):
            percentiles = "array%(percentiles)s" % {'percentiles': percentiles}
            default_output_field = ArrayField(default_output_field)

        output_field = output_field or default_output_field
        super().__init__(
            expression, output_field=output_field, percentiles=percentiles, **extra)

    @property
    def percentiles(self) -> typing.Union[float, typing.List[float]]:
        return list(self._percentiles) if isinstance(
            self._percentiles, collections.abc.Sequence) else self._percentiles

    @property
    def continuous(self) -> bool:
        return self._continuous

    @property
    def percentile_names(self) -> typing.Union[str, typing.List[str]]:
        return [str(int(p*100)) for p in self._percentiles] if isinstance(
            self._percentiles, collections.abc.Sequence) else str(int(self._percentiles*100))

