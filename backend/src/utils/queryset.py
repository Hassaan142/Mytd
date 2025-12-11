# -*- coding: utf-8 -*-
"""
taken from https://github.com/chrisdev/django-pandas
"""

from __future__ import annotations

import typing

import pandas as pd

from django.db import models


__all__ = ['DataFrameQuerySet']


class DataFrameQuerySet(models.QuerySet):

    def to_dataframe(
            self,
            *fieldnames: str,
            index: typing.Optional[typing.Sequence[str]] = None,
            coerce_float: bool = False) -> pd.DataFrame:
        """
        Returns a DataFrame from the queryset

        Paramaters
        -----------

        fieldnames:  The model field names(columns) to utilise in creating
                     the DataFrame. You can span a relationships in the usual
                     Django ORM way by using the foreign key field name
                     separated by double underscores and refer to a field
                     in a related model.


        index:  specify the field to use  for the index. If the index
                field is not in fieldnames it will be appended.

        coerce_float:   Attempt to convert values to non-string, non-numeric
                        objects (like decimal.Decimal) to floating point.
        """
        is_values_qs = self._iterable_class == models.query.ValuesIterable
        index = (index,) if isinstance(index, str) else index or ()

        if fieldnames:
            fieldnames = pd.unique(fieldnames + tuple(index))

        elif is_values_qs:
            annotation_field_names = list(self.query.annotation_select)
            extra_field_names = list(self.query.extra_select)
            select_field_names = list(self.query.values_select)

            fieldnames = pd.unique(
                select_field_names + annotation_field_names +
                extra_field_names
            )

        else:
            fields = self.model._meta.fields
            fieldnames = [f.name for f in fields]

        recs = list(self) if is_values_qs else list(self.values_list(*fieldnames))
        df = pd.DataFrame.from_records(recs, columns=fieldnames, coerce_float=coerce_float)

        if index:
            df.set_index(list(index), inplace=True)

        return df


DataFrameManager = models.Manager.from_queryset(DataFrameQuerySet)
