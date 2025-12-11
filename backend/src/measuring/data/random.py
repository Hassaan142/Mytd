# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import csv
import datetime
import itertools
import random
from operator import itemgetter

from utils.datetime import format_timedelta


__all__ = ["generate_random_data", "generate_random_data_file"]


def generate_random_data(
    start,
    end,
    adt=None,
    amount=None,
    speed_mu=None,
    speed_sigma=None,
    vehicle_classes=None,
    vehicle_class_weights=None,
    directions=None,
    track_weights=None,
    time_frame=None,
    daily_hour_weights=None,
    qualifiers=None,
    qualifier_weights=None,
    microseconds=False,
):
    """
    Generate random data from provided figures
    """

    # set defaults
    adt = adt or (
        (amount / ((end - start).total_seconds() / 86400)) if amount else 5000
    )
    speed_mu = speed_mu or 50
    speed_sigma = speed_sigma or 5

    vehicle_classes = vehicle_classes or (
        "car",
        "bicycle",
        "motorbike",
        "car-trailer",
        "transporter-with-window",
        "transporter-without-window",
        "truck",
        "truck-with-trailer",
        "semi-trailer-truck",
        "bus",
    )

    vehicle_class_weights = vehicle_class_weights or (
        70,
        2,
        5,
        2,
        4,
        1,
        10,
        2,
        1,
        3,
    )

    directions = sorted(
        directions
        or (
            1,
            2,
            3,
            4,
        )
    )
    tracks = list(itertools.product(*[directions] * 2))

    track_weight = 1 / (len(tracks) - len(directions))
    track_weights = track_weights or [
        0 if len(set(track)) == 1 else track_weight for track in tracks
    ]

    time_frame = time_frame or (
        datetime.time(6),
        datetime.time(18),
    )

    daily_hour_weights = daily_hour_weights or (
        17,
        11,
        7,
        6,
        4,
        7,
        12,
        17,
        34,
        48,
        57,
        71,
        74,
        82,
        78,
        80,
        64,
        72,
        71,
        57,
        47,
        36,
        20,
        27,
    )

    qualifiers = qualifiers or (100,)
    qualifier_weights = qualifier_weights or (1,)

    # some additional initialization
    data = []

    # generate
    object_id_counter = 1
    while start < end:
        day_end = start.replace(hour=23, minute=59, second=59, microsecond=999999)
        if day_end > end:
            day_end = end

        day_count = round(adt * ((day_end - start).total_seconds() / 86400.0))
        vehicle_classes_dist = random.choices(
            vehicle_classes, weights=vehicle_class_weights, k=day_count
        )

        day_tracks = random.choices(tracks, weights=track_weights, k=day_count)

        qualifiers_dist = random.choices(
            qualifiers, weights=qualifier_weights, k=day_count
        )

        if start.time().replace(microsecond=0) == day_end.time().replace(microsecond=0):
            break

        start_time, end_time = time_frame
        if start.time() > start_time:
            start_time = start.time()
        if day_end.time() < end_time:
            end_time = day_end.time()
        start_hour, end_hour = start_time.hour, end_time.hour + (
            1 if end_time.minute or end_time.second else 0
        )
        hours_weights = list(daily_hour_weights[start_hour:end_hour])
        hours = []
        if hours_weights:
            hours_weights[0] *= (60 - start_time.minute) / 60
            hours_weights[-1] /= 60 / (end_time.minute + 1)
            hours = random.choices(
                range(start_hour, end_hour), weights=hours_weights, k=day_count
            )

        for i, hour in enumerate(hours):
            origin = day_tracks[i][0]
            destination = day_tracks[i][1]
            speed = round(random.gauss(speed_mu, speed_sigma))

            minute_min = start_time.minute if hour == start_time.hour else 0
            minute_max = end_time.minute if hour == end_time.hour else 59
            minute = random.randint(minute_min, minute_max)
            second_min = (
                start_time.second
                if hour == start_time.hour and start_time.minute == minute
                else 0
            )
            second_max = (
                end_time.second
                if hour == end_time.hour and end_time.minute == minute
                else 59
            )
            second = random.randint(second_min, second_max)
            microsecond = 0
            if microseconds:
                microsecond_min = (
                    start_time.microsecond
                    if hour == start_time.hour
                    and start_time.minute == minute
                    and start_time.second == second
                    else 0
                )
                microsecond_max = (
                    end_time.microsecond
                    if hour == end_time.hour
                    and end_time.minute == minute
                    and end_time.second == second
                    else 999999
                )
                microsecond = random.randint(microsecond_min, microsecond_max)

            data.append(
                [
                    start.replace(
                        hour=hour, minute=minute, second=second, microsecond=microsecond
                    ),
                    origin,
                    destination,
                    vehicle_classes_dist[i],
                    speed,
                    qualifiers_dist[i],
                    object_id_counter,
                ]
            )
            object_id_counter += 1

        start = day_end + datetime.timedelta(microseconds=1)

    return sorted(data, key=itemgetter(0))


def generate_random_data_file(
    output_file, start, end, distance=10, track_id_f=None, **kwargs
):
    data = generate_random_data(start, end, **kwargs)

    rows = []
    track_id = 0
    if track_id_f is None:
        track_id_f = lambda ind: random.randint(track_id, track_id + 50)

    for ind, row in enumerate(data):
        track_id = track_id_f(ind)
        time_origin = row[0] - start
        rows.append(
            (
                format_timedelta(time_origin),
                row[1],
                format_timedelta(
                    time_origin
                    + datetime.timedelta(
                        microseconds=round((3600000.0 / row[4]) * distance)
                    )
                ),
                row[2],
                row[3],
                row[5],
                f"trackID{track_id}",
            )
        )

    cw = csv.writer(output_file, delimiter=" ")
    cw.writerows(rows)
