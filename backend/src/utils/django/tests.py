# -*- coding: utf-8 -*-
""" """

from __future__ import annotations

from unittest import mock

from Crypto.PublicKey import RSA
from django.contrib.contenttypes.models import ContentType
from django.core import exceptions
from django.test import TestCase

import reporting
from measuring.tests.factory import ArgosMeasurementFactory
from reporting.models import PdfReport, Report, XlsReport
from reporting.tests.factory import PdfReportFactory, XlsReportFactory
from utils.django.validators import (
    FrequencyValidator,
    RSAKeyValidator,
    RSAPrivateKeyValidator,
    RSAPublicKeyValidator,
)


class FrequencyValidatorTestCase(TestCase):

    def test_simple_valid(self):
        validator = FrequencyValidator()
        validator("15T")
        validator("10s")
        validator("1h")
        validator("1M")
        validator("1Y")
        validator("1W")

    def test_invalid_freq(self):
        validator = FrequencyValidator()
        with self.assertRaises(exceptions.ValidationError) as exc_info:
            validator("invalid")
        self.assertEqual(exc_info.exception.messages[0], "Enter a valid frequency.")
        self.assertEqual(exc_info.exception.code, "invalid_frequency")

    def test_custom_messages_and_code(self):
        message = "Custom invalid"
        code = "inv_freq"
        validator = FrequencyValidator(message=message, code=code)
        with self.assertRaises(exceptions.ValidationError) as exc_info:
            validator("invalid")
        self.assertEqual(exc_info.exception.messages[0], message)
        self.assertEqual(exc_info.exception.code, code)

    def test_deconstruct(self):
        message = "Custom invalid"
        code = "inv_freq"
        validator = FrequencyValidator(message=message, code=code)
        path, args, kwargs = validator.deconstruct()
        self.assertEqual(path, "utils.django.validators.FrequencyValidator")
        self.assertEqual(args, ())
        self.assertEqual(kwargs, {"message": message, "code": code})


class PolymorphicBaseProxyModelTestCase(TestCase):
    """
    Tests for `PolymorphicBaseProxyModel`

    We misuse the `reporting.Report` proxy models for testing since
    we can not easily create ad-hoc test models especially for this tes case
    """

    def test_build(self):
        pdf_report = PdfReportFactory.build(
            # `ArgosMeasurementFactory` currently does not support build
            # so we need to set a created instance manually
            measurement=ArgosMeasurementFactory()
        )
        self.assertEqual(
            pdf_report.proxy_content_type,
            ContentType.objects.get_for_model(PdfReport, for_concrete_model=False),
        )
        xls_report = XlsReportFactory.build(
            # `ArgosMeasurementFactory` currently does not support build
            # so we need to set a created instance manually
            measurement=ArgosMeasurementFactory()
        )
        self.assertEqual(
            xls_report.proxy_content_type,
            ContentType.objects.get_for_model(XlsReport, for_concrete_model=False),
        )

    def test_create(self):
        mock.patch.object(
            reporting.models.PdfReport, "create_report_file", autospec=True
        )

        PdfReportFactory()
        self.assertTrue(
            PdfReport.objects.filter(
                proxy_content_type=ContentType.objects.get_for_model(
                    PdfReport, for_concrete_model=False
                )
            ).exists()
        )

    def test_poly_queryset(self):
        with mock.patch("measuring.models.get_pdf_reporter"):
            pdf_report = PdfReportFactory()
        with mock.patch("measuring.models.get_xls_reporter"):
            xls_report = XlsReportFactory()

        self.assertQuerySetEqual(
            Report.objects.all(), [pdf_report, xls_report], ordered=False
        )
        self.assertQuerySetEqual(PdfReport.objects.all(), [pdf_report], ordered=False)
        self.assertQuerySetEqual(XlsReport.objects.all(), [xls_report], ordered=False)


class RSAKeyValidatorTestCase(TestCase):

    def test_simple_valid(self):
        validator = RSAKeyValidator()
        key = RSA.generate(2048)
        validator(key.export_key().decode("ascii"))
        validator(key.publickey().export_key().decode("ascii"))

    def test_invalid_rsa_key_format(self):
        validator = RSAKeyValidator()
        with self.assertRaises(exceptions.ValidationError) as exc_info:
            validator("invalid")
        self.assertEqual(
            exc_info.exception.messages[0],
            "Enter an RSA key in a valid encoded standard form.",
        )
        self.assertEqual(exc_info.exception.code, "invalid_format")

    def test_custom_messages_and_code(self):
        message = "Custom invalid"
        code = "inv_key"
        validator = RSAKeyValidator(
            invalid_format_message=message, invalid_format_code=code
        )
        with self.assertRaises(exceptions.ValidationError) as exc_info:
            validator("invalid")
        self.assertEqual(exc_info.exception.messages[0], message)
        self.assertEqual(exc_info.exception.code, code)

    def test_deconstruct(self):
        message = "Custom invalid"
        code = "inv_key"
        validator = RSAKeyValidator(
            invalid_format_message=message, invalid_format_code=code
        )
        path, args, kwargs = validator.deconstruct()
        self.assertEqual(path, "utils.django.validators.RSAKeyValidator")
        self.assertEqual(args, ())
        self.assertEqual(
            kwargs, {"invalid_format_message": message, "invalid_format_code": code}
        )


class RSAPrivateKeyValidatorTestCase(TestCase):

    def setUp(self):
        key = RSA.generate(2048)
        self._encoded_private_key = key.export_key().decode("ascii")
        self._encoded_public_key = key.publickey().export_key().decode("ascii")

    def test_simple_valid(self):
        validator = RSAPrivateKeyValidator()
        validator(self._encoded_private_key)

    def test_no_a_private_key(self):
        validator = RSAPrivateKeyValidator()
        with self.assertRaises(exceptions.ValidationError) as exc_info:
            validator(self._encoded_public_key)
        self.assertEqual(
            exc_info.exception.messages[0],
            "RSA key is a public key and not a private key.",
        )
        self.assertEqual(exc_info.exception.code, "not_a_private_key")

    def test_custom_messages_and_code(self):
        message = "Custom invalid"
        code = "no_private_key"
        validator = RSAPrivateKeyValidator(
            not_a_private_key_message=message, not_a_private_key_code=code
        )
        with self.assertRaises(exceptions.ValidationError) as exc_info:
            validator(self._encoded_public_key)
        self.assertEqual(exc_info.exception.messages[0], message)
        self.assertEqual(exc_info.exception.code, code)

    def test_deconstruct(self):
        message_invalid = "Custom invalid"
        code_invalid = "inv_key"
        message_wrong_key_type = "Wrong key type"
        code_wrong_key_type = "wrong_key_type"
        validator = RSAPrivateKeyValidator(
            invalid_format_message=message_invalid,
            invalid_format_code=code_invalid,
            not_a_private_key_message=message_wrong_key_type,
            not_a_private_key_code=code_wrong_key_type,
        )
        path, args, kwargs = validator.deconstruct()
        self.assertEqual(path, "utils.django.validators.RSAPrivateKeyValidator")
        self.assertEqual(args, ())
        self.assertEqual(
            kwargs,
            {
                "invalid_format_message": message_invalid,
                "invalid_format_code": code_invalid,
                "not_a_private_key_message": message_wrong_key_type,
                "not_a_private_key_code": code_wrong_key_type,
            },
        )


class RSAPublicKeyValidatorTestCase(TestCase):

    def setUp(self):
        key = RSA.generate(2048)
        self._encoded_private_key = key.export_key().decode("ascii")
        self._encoded_public_key = key.publickey().export_key().decode("ascii")

    def test_simple_valid(self):
        validator = RSAPublicKeyValidator()
        validator(self._encoded_public_key)

    def test_no_a_public_key(self):
        validator = RSAPublicKeyValidator()
        with self.assertRaises(exceptions.ValidationError) as exc_info:
            validator(self._encoded_private_key)
        self.assertEqual(
            exc_info.exception.messages[0],
            "RSA key is a private key and not a public key.",
        )
        self.assertEqual(exc_info.exception.code, "not_a_public_key")

    def test_custom_messages_and_code(self):
        message = "Custom invalid"
        code = "no_public_key"
        validator = RSAPublicKeyValidator(
            not_a_public_key_message=message, not_a_public_key_code=code
        )
        with self.assertRaises(exceptions.ValidationError) as exc_info:
            validator(self._encoded_private_key)
        self.assertEqual(exc_info.exception.messages[0], message)
        self.assertEqual(exc_info.exception.code, code)

    def test_deconstruct(self):
        message_invalid = "Custom invalid"
        code_invalid = "inv_key"
        message_wrong_key_type = "Wrong key type"
        code_wrong_key_type = "wrong_key_type"
        validator = RSAPublicKeyValidator(
            invalid_format_message=message_invalid,
            invalid_format_code=code_invalid,
            not_a_public_key_message=message_wrong_key_type,
            not_a_public_key_code=code_wrong_key_type,
        )
        path, args, kwargs = validator.deconstruct()
        self.assertEqual(path, "utils.django.validators.RSAPublicKeyValidator")
        self.assertEqual(args, ())
        self.assertEqual(
            kwargs,
            {
                "invalid_format_message": message_invalid,
                "invalid_format_code": code_invalid,
                "not_a_public_key_message": message_wrong_key_type,
                "not_a_public_key_code": code_wrong_key_type,
            },
        )
