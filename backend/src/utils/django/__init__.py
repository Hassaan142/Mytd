# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations


def load_django():
    try:
        import django
    except ImportError:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        )
    django.setup()
