import datetime
import typing


def find_delimiter(f: typing.IO, delimiters: str) -> typing.Optional[str]:
    f_data_pos = f.tell()
    data_probe = f.read(1024)
    f.seek(f_data_pos)
    if not data_probe:
        return None
    rows = data_probe.split("\n")
    if len(rows) and rows[0].startswith("from_timestamp"):  # Header row
        rows.pop(0)
    if not len(rows):
        return None
    for delimiter in delimiters:
        row = rows[0].split(delimiter)
        try:
            parse_duration(row[0])
        except ValueError:
            continue
        else:
            return delimiter
    return None


def parse_duration(duration: str) -> datetime.timedelta:
    try:
        str_time, str_fraction = duration.split(".")
    except ValueError:
        str_time = duration
        fraction = 0
    else:
        fraction = int(str_fraction + "0" * (6 - len(str_fraction)))
    hours, minutes, seconds = map(int, str_time.split(":"))
    return datetime.timedelta(
        hours=hours, minutes=minutes, seconds=seconds, microseconds=fraction
    )
