# -*- coding: utf-8 -*-
"""
Google Cloud Platform API client functions
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
from enum import Enum
from urllib.parse import urlencode, urlparse

import requests
import typing

__all__ = [
    'ImageFormat', 'MapType', 'get_static_map_with_centered_marker'
]


_STATIC_MAPS_URL = 'https://maps.googleapis.com/maps/api/staticmap'


class ImageFormat(Enum):
    PNG = 'png'
    PNG32 = 'png32'
    GIF = 'gif'
    JPG = 'jpg'


class MapType(Enum):
    ROADMAP = 'roadmap'
    SATELLITE = 'satellite'
    TERRAIN = 'terrain'
    HYBRID = 'hybrid'


def _get_signature(url: str, params: typing.Dict, secret: str) -> str:
    """ get URL signature """
    params_enc = urlencode(params)
    path = urlparse(url).path
    return base64.urlsafe_b64encode(hmac.new(
        base64.b64decode(secret), '{}?{}'.format(
            path, params_enc).encode('UTF-8'), hashlib.sha1).digest())


def get_static_map_with_centered_marker(
        key: str,
        secret: str,
        center: typing.Tuple[float, float],
        width: int, height: int,
        zoom: int=None,
        scale: int=None,
        img_fmt: ImageFormat=None,
        map_type: MapType=None,
        language: str=None) -> io.BytesIO:
    """ Query Static Maps API """
    params = {
        'key': key,
        'center': ','.join(str(v) for v in center),
        'size': '{}x{}'.format(width, height)
    }
    if scale:
        params['scale'] = scale
    if zoom:
        params['zoom'] = zoom
    if img_fmt:
        params['format'] = img_fmt.value
    if map_type:
        params['maptype'] = map_type.value
    if language:
        params['language'] = language

    params['signature'] = _get_signature(_STATIC_MAPS_URL, params, secret)
    r = requests.get(_STATIC_MAPS_URL, params=params)
    r.raise_for_status()
    return io.BytesIO(r.content)


