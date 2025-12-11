# -*- coding: utf-8 -*-
"""
"""
import typing
from enum import unique, IntEnum


__all__ = ['build_tracks_from_counting_data', 'ArgosDirections']

from unittest import mock

from track_counting.component.track_summary import TrackSummary


def build_tracks_from_counting_data(counting_data: typing.Sequence[typing.Sequence]):
    tracks = []
    for values in counting_data:
        track_id = values[6]
        data = TrackSummary(track_id)
        data.enter_port = ord(values[1]) - 65
        data.enter_port_time = values[0]
        data.enter_port_name = values[1]
        data.exit_port = ord(values[3]) - 65
        data.exit_port_time = values[2]
        data.exit_port_name = values[3]
        data.class_name = values[4]
        data.score = values[5]
        data.track_id = track_id
        track_mock = mock.Mock()
        track_mock.get_count_info.return_value = data
        tracks.append(track_mock)
    return tracks


@unique
class ArgosDirections(IntEnum):
    NORTH = 0
    WEST = 1
    SOUTH = 2
    EAST = 3
    NORTH_WEST = 4
    SOUTH_WEST = 5
    SOUTH_EAST = 6
    NORTH_EAST = 7