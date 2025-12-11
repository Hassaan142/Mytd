# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from io import BytesIO

from PIL import Image
from django.core.cache import cache
from django.test import TestCase
from rest_framework import serializers

from utils.drf.fields import FrequencyField, ImageFromCacheField


class FrequencyFieldTestCase(TestCase):

    def setUp(self):
        self.field = FrequencyField()

    def test_valid_input(self):
        self.assertEqual(self.field.run_validation('2h'), '2h')

    def test_integer_input(self):
        self.assertEqual(self.field.run_validation(20), '20T')

    def test_invalid_input(self):
        with self.assertRaises(serializers.ValidationError) as exc_info:
            self.field.run_validation('invalid')
        self.assertEqual(exc_info.exception.detail, ['Enter a valid frequency.'])

    def test_output(self):
        self.assertEqual(self.field.to_representation('1Y'), '1Y')


class ImageFromCacheFieldTestCase(TestCase):

    def setUp(self):
        self.field = ImageFromCacheField()
        self.img = Image.new('RGB', size=(50, 50))
        self.img_f = BytesIO()
        self.img.save(self.img_f, 'JPEG')
        self.img_f.seek(0)

    def test_valid_input(self):
        img_f_content = self.img_f.getvalue()
        cache.set('img_f_key', img_f_content)
        self.assertEqual(self.field.run_validation(
            'img_f_key').read(), img_f_content)

    def test_invalid_input(self):
        with self.assertRaises(serializers.ValidationError) as exc_info:
            self.field.run_validation('non_existing_key')
        self.assertEqual(exc_info.exception.detail, ['The submitted key does not point to a valid file.'])

