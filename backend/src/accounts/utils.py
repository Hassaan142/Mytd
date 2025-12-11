# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from django.contrib.auth.tokens import default_token_generator

account_confirm_token_generator = default_token_generator
password_reset_token_generator = default_token_generator
