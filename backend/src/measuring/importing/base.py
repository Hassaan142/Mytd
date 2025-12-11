# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations


__all__ = ['ParserError', 'EmptyCountingFileException']


class ParserError(Exception):
    pass


class EmptyCountingFileException(ParserError):
    pass
