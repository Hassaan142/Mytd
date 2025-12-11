# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import typing

import numpy as np
import pandas as pd

__all__ = ['replace_df_nan']


def replace_df_nan(
        df: typing.Union[pd.DataFrame, pd.Series],
        nan: typing.Optional[typing.Any] = np.nan) -> typing.Union[pd.DataFrame, pd.Series]:
    # Replace infinities with NaN first
    df.replace([np.inf, -np.inf], np.nan, inplace=True)

    if nan is None:
        # Convert to object dtype to handle None
        df = df.astype(object)
        # Use where to replace NaN with None
        df = df.where(pd.notnull(df), None)
    else:
        # Use where to replace NaN with specified value
        df = df.where(pd.notnull(df), nan)
    return df
