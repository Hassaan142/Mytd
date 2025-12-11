import datetime

from django.utils.formats import date_format


def locale_date_format(dt: datetime.datetime):
    return " ".join([date_format(dt, "SHORT_DATE_FORMAT"), dt.strftime("%H:%M:%S")])
