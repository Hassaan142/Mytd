# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import semver
from Crypto.PublicKey import RSA
from cryptography import x509
from cryptography.hazmat.backends import default_backend
from django.contrib.postgres.validators import KeysValidator
from django.core.exceptions import ValidationError
from django.utils.deconstruct import deconstructible
from django.utils.translation import gettext_lazy as _
from pandas.tseries.frequencies import to_offset
from pandas.tseries.offsets import Week, QuarterEnd, MonthEnd, YearEnd


@deconstructible
class SubKeysValidator(KeysValidator):
    """A validator designed for HStore to require/restrict a subset of keys."""

    def __call__(self, value):
        keys = set(value)
        if self.strict:
            extra_keys = keys - self.keys
            if extra_keys:
                raise ValidationError(
                    self.messages["extra_keys"],
                    code="extra_keys",
                    params={"keys": ", ".join(extra_keys)},
                )


@deconstructible
class FrequencyValidator:
    message = _("Enter a valid frequency.")
    code = "invalid_frequency"

    def __init__(self, message=None, code=None):
        if message is not None:
            self.message = message
        if code is not None:
            self.code = code

    def __call__(self, value):
        try:
            offset = to_offset(value)
        except ValueError:
            raise ValidationError(self.message, code=self.code)

        try:
            offset.delta.total_seconds()
        except AttributeError:
            if (
                not isinstance(
                    offset,
                    (
                        Week,
                        MonthEnd,
                        QuarterEnd,
                        YearEnd,
                    ),
                )
                and offset.n == 1
            ):
                raise ValidationError(self.message, code=self.code)

    def __eq__(self, other):
        return (
            isinstance(other, FrequencyValidator)
            and (self.message == other.message)
            and (self.code == other.code)
        )


@deconstructible
class RSAKeyValidator:
    invalid_format_message = _("Enter an RSA key in a valid encoded standard form.")
    invalid_format_code = "invalid_format"

    def __init__(self, invalid_format_message=None, invalid_format_code=None):
        if invalid_format_message is not None:
            self.invalid_format_message = invalid_format_message
        if invalid_format_code is not None:
            self.invalid_format_code = invalid_format_code

    def __call__(self, value):
        try:
            return RSA.import_key(value)
        except (ValueError, TypeError, IndexError):
            raise ValidationError(
                self.invalid_format_message, code=self.invalid_format_code
            )

    def __eq__(self, other):
        return (
            isinstance(other, RSAKeyValidator)
            and (self.invalid_format_message == other.invalid_format_message)
            and (self.invalid_format_code == other.invalid_format_code)
        )


@deconstructible
class RSAPrivateKeyValidator(RSAKeyValidator):
    not_a_private_key_message = _("RSA key is a public key and not a private key.")
    not_a_private_key_code = "not_a_private_key"

    def __init__(
        self,
        not_a_private_key_message=None,
        not_a_private_key_code=None,
        *args,
        **kwargs,
    ):
        if not_a_private_key_message is not None:
            self.not_a_private_key_message = not_a_private_key_message
        if not_a_private_key_code is not None:
            self.not_a_private_key_code = not_a_private_key_code
        super().__init__(*args, **kwargs)

    def __call__(self, value):
        key = super().__call__(value)
        if not key.has_private():
            raise ValidationError(
                self.not_a_private_key_message, code=self.not_a_private_key_code
            )

    def __eq__(self, other):
        return super().__eq__(other) and (
            (self.not_a_private_key_message == other.not_a_private_key_message)
            and (self.not_a_private_key_code == other.not_a_private_key_code)
        )


@deconstructible
class RSAPublicKeyValidator(RSAKeyValidator):
    not_a_public_key_message = _("RSA key is a private key and not a public key.")
    not_a_public_key_code = "not_a_public_key"

    def __init__(
        self, not_a_public_key_message=None, not_a_public_key_code=None, *args, **kwargs
    ):
        if not_a_public_key_message is not None:
            self.not_a_public_key_message = not_a_public_key_message
        if not_a_public_key_code is not None:
            self.not_a_public_key_code = not_a_public_key_code
        super().__init__(*args, **kwargs)

    def __call__(self, value):
        key = super().__call__(value)
        if key.has_private():
            raise ValidationError(
                self.not_a_public_key_message, code=self.not_a_public_key_code
            )

    def __eq__(self, other):
        return super().__eq__(other) and (
            (self.not_a_public_key_message == other.not_a_public_key_message)
            and (self.not_a_public_key_code == other.not_a_public_key_code)
        )


@deconstructible
class CsrValidator:
    invalid_format_message = _("Enter a valid 509 certificate signing request in PEM format.")
    invalid_format_code = "invalid_format"

    def __init__(self, invalid_format_message=None, invalid_format_code=None):
        if invalid_format_message is not None:
            self.invalid_format_message = invalid_format_message
        if invalid_format_code is not None:
            self.invalid_format_code = invalid_format_code

    def __call__(self, value):
        try:
            return x509.load_pem_x509_csr(value.encode(), default_backend())
        except ValueError:
            raise ValidationError(
                self.invalid_format_message, code=self.invalid_format_code
            )

    def __eq__(self, other):
        return (
            isinstance(other, CsrValidator)
            and (self.invalid_format_message == other.invalid_format_message)
            and (self.invalid_format_code == other.invalid_format_code)
        )


@deconstructible
class UniqueValuesValidator:
    message = _("Values are not unique.")
    code = "unique"

    def __init__(self, message=None, code=None):
        if message is not None:
            self.message = message
        if code is not None:
            self.code = code

    def __call__(self, value):
        if len(value) != len(set(value)):
            raise ValidationError(self.message, code=self.code)

    def __eq__(self, other):
        return (
            isinstance(other, UniqueValuesValidator)
            and (self.message == other.message)
            and (self.code == other.code)
        )


@deconstructible
class SemVerValidator:
    message = _(
        "Match expression parameter should be in format <op><ver>. "
        "Where <op> is one of ['<', '>', '==', '<=', '>=', '!=']."
    )
    code = "invalid_semver_expression"

    def __init__(self, message=None, code=None):
        if message is not None:
            self.message = message
        if code is not None:
            self.code = code

    def __call__(self, value):
        try:
            semver.match("0.0.0", value)
        except ValueError:
            raise ValidationError(self.message, code=self.code)

    def __eq__(self, other):
        return (
            isinstance(other, SemVerValidator)
            and (self.message == other.message)
            and (self.code == other.code)
        )
