# -*- coding: utf-8 -*-
import json
from unittest.mock import patch

from django.urls import re_path
from django.test import override_settings
from rest_framework.response import Response
from rest_framework.test import APITestCase
from rest_framework.views import APIView

from accounts.permissions import AllowAny


class MockView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, **kwargs):
        return Response({'camel_case': 'test'})

    def post(self, request, **kwargs):
        return Response()


urlpatterns = [
    re_path(r'^camel-case$', MockView.as_view()),
]


@override_settings(ROOT_URLCONF='mytd2.api.tests.test_drf_settings')
class DrfSettingsTests(APITestCase):

    def test_json_response_is_camel_case(self):
        response = self.client.get('/camel-case')
        self.assertEqual(json.loads(response.content), {'camelCase': 'test'})

    def test_request_body_is_converted_to_snake_case(self):
        def mocked_post(view_obj, request, **kwargs):
            self.assertEqual(request.data, {'camel_case': 'test'})
            return Response()
        with patch.object(MockView, 'post', new=mocked_post):
            self.client.post(
                '/camel-case', data=json.dumps({'camelCase': 'test'}),
                content_type='application/json')
