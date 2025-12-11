# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import datetime
import pandas as pd
import typing

from django.db.models import Field, DateTimeField, DateField, TimeField, IntegerField
from django.db.models.expressions import BaseExpression
from django.db.models.functions.datetime import TruncBase
from pandas.tseries.frequencies import to_offset
from pandas.tseries.offsets import MonthEnd, Week, QuarterEnd, YearEnd

__all__ = ["TruncFreq", "TypeFreq", "freq_to_time_interval"]


TypeFreq = typing.Union[str, tuple, datetime.timedelta, pd.DateOffset]


def _get_kind_and_seconds_interval(freq: TypeFreq):
    # TODO: accept valid kinds like day, hour, month, etc.
    try:
        offset = to_offset(freq)
    except ValueError:
        raise ValueError("Invalid frequency: {}".format(freq))

    try:
        interval = offset.delta.total_seconds()
    except AttributeError:
        if isinstance(offset, Week) and offset.n == 1:
            return "week", None
        elif isinstance(offset, MonthEnd) and offset.n == 1:
            return "month", None
        elif isinstance(offset, QuarterEnd) and offset.n == 1:
            return "quarter", None
        elif isinstance(offset, YearEnd) and offset.n == 1:
            return "year", None
        raise ValueError("Invalid frequency: {}".format(freq))

    if interval == 1:
        return "second", None
    elif interval == 60:
        return "minute", None
    elif interval == 60 * 60:
        return "hour", None
    elif interval == 60 * 60 * 24:
        return "day", None

    return "second", interval


class TruncFreq(TruncBase):
    """ """

    # TODO: MySQL / Oracle compatibility

    def __init__(
        self,
        expression: typing.Union[str, BaseExpression],
        freq: TypeFreq,
        output_field: typing.Optional[Field] = None,
        tzinfo: typing.Optional[datetime.tzinfo] = None,
        **extra,
    ):

        self.kind, self.interval = _get_kind_and_seconds_interval(freq)
        super().__init__(expression, output_field=output_field, tzinfo=tzinfo, **extra)

    def as_sql(self, compiler, connection):
        sql, params = super().as_sql(compiler=compiler, connection=connection)
        if self.interval:
            # TODO: Extract(epoch from timestamp) not working in mysql and oracle
            lhs_output_field = self.lhs.output_field
            if isinstance(lhs_output_field, DateTimeField):
                tzname = self.get_tzname()
                extract_epoch_sql, additional_params = connection.ops.datetime_extract_sql(
                    "epoch", sql, params, tzname
                )
            elif isinstance(lhs_output_field, DateField):
                extract_epoch_sql, additional_params = connection.ops.date_extract_sql("epoch", sql, params)
            elif isinstance(lhs_output_field, TimeField):
                extract_epoch_sql, additional_params = connection.ops.time_extract_sql("epoch", sql, params)
            else:
                # resolve_expression has already validated the output_field so this
                # assert should never be hit.
                assert False, "Tried to {} from an invalid type.".format(
                    self.__class__.__name__
                )

            seconds_sql = "MOD(CAST({sql} AS {db_type}), {mod})".format(
                sql=extract_epoch_sql,
                db_type=IntegerField().cast_db_type(connection),
                mod=self.interval,
            )
            interval_1s = datetime.timedelta(seconds=1)
            if connection.features.has_native_duration_field:
                date_interval_1s_sql = "%s"
                params += (interval_1s, *additional_params)
            else:
                date_interval_1s_sql = connection.ops.date_interval_sql(
                    datetime.timedelta(seconds=1)
                )

            sql = "{timestamp} - {interval_1s} * {seconds}".format(
                timestamp=sql, interval_1s=date_interval_1s_sql, seconds=seconds_sql
            )

        return sql, params


def freq_to_time_interval(freq: TypeFreq):
    kind, interval = _get_kind_and_seconds_interval(freq)
    return f"{int(interval or 1)} {kind}"
