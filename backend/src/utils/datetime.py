# -*- coding: utf-8 -*-

import datetime


def format_timedelta(val: datetime.timedelta, microseconds=False):
    """format timedelta object to `00:00:00.000`"""
    seconds = val.total_seconds()
    hours, remainder = divmod(int(seconds), 3600)
    minutes, seconds = divmod(remainder, 60)
    s = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    if microseconds:
        return s + f".{val.microseconds:06d}"
    milliseconds = round(val.microseconds / 1000)
    return s + f".{milliseconds:03d}"


def convert_time_to_seconds(val: datetime.time):
    return int(
        datetime.timedelta(
            hours=val.hour, minutes=val.minute, seconds=val.second
        ).total_seconds()
    )


def filter_iso_weekdays_in_period(period, selected_weekdays):
    start, end = period
    valid_weekdays = set()

    current_day = start
    while current_day <= end:
        if current_day.isoweekday() in selected_weekdays:
            valid_weekdays.add(current_day.isoweekday())
        current_day += datetime.timedelta(days=1)

    return sorted(list(valid_weekdays))
