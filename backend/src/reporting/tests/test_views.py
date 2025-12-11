# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

import datetime
import tempfile
from io import BytesIO
from unittest import mock

import factory
import pytz
from PIL import Image
from django.core.cache import cache
from django.core.files.base import File, ContentFile
from django.test import override_settings, TestCase
from django.utils import timezone
from django.utils.duration import duration_string
from rest_framework import status
from rest_framework.reverse import reverse
from rest_framework.test import APIClient

from measuring.utils.datastructures import MeasuringObjectMultiDirection
from reporting.models import PdfReport, XlsReport
from reporting.tests.factory import PdfReportFactory, XlsReportFactory
from utils.tests import APIClientUploadFileMixin, AuthAPIClientMixin


class ReportingAPIClientMixin(APIClientUploadFileMixin):
    """
    API client functionality for reporting app
    """

    def get_pdf_reports(self):
        url = reverse('v1:reporting:pdf-report-list')
        return self.get(url)

    def get_pdf_report(self, pk):
        url = reverse('v1:reporting:pdf-report-detail', kwargs={'pk': pk})
        return self.get(url)

    def create_pdf_report(self, **kwargs):
        url = reverse('v1:reporting:pdf-report-list')
        return self.post(url, data=kwargs, format='json')

    def update_pdf_report(self, pk, **kwargs):
        url = reverse('v1:reporting:pdf-report-detail', kwargs={'pk': pk})
        return self.put(url, data=kwargs, format='json')

    def change_pdf_report(self, pk, **kwargs):
        url = reverse('v1:reporting:pdf-report-detail', kwargs={'pk': pk})
        return self.patch(url, data=kwargs, format='json')

    def delete_pdf_report(self, pk):
        url = reverse('v1:reporting:pdf-report-detail', kwargs={'pk': pk})
        return self.delete(url, format='json')

    def upload_report_logo(self, f, content_type='image/jpeg'):
        url = reverse('v1:reporting:report-upload-logo')
        return self.put_file(url, f, content_type=content_type)

    def get_xls_reports(self):
        url = reverse('v1:reporting:xls-report-list')
        return self.get(url)

    def get_xls_report(self, pk):
        url = reverse('v1:reporting:xls-report-detail', kwargs={'pk': pk})
        return self.get(url)

    def create_xls_report(self, **kwargs):
        url = reverse('v1:reporting:xls-report-list')
        return self.post(url, data=kwargs, format='json')

    def update_xls_report(self, pk, **kwargs):
        url = reverse('v1:reporting:xls-report-detail', kwargs={'pk': pk})
        return self.put(url, data=kwargs, format='json')

    def change_xls_report(self, pk, **kwargs):
        url = reverse('v1:reporting:xls-report-detail', kwargs={'pk': pk})
        return self.patch(url, data=kwargs, format='json')

    def delete_xls_report(self, pk):
        url = reverse('v1:reporting:xls-report-detail', kwargs={'pk': pk})
        return self.delete(url, format='json')
    

class ReportingAPIClient(AuthAPIClientMixin, ReportingAPIClientMixin, APIClient):
    """
    API client for reporting app
    """


class PdfReportingAPITests(TestCase):
    client_class = ReportingAPIClient

    @override_settings(MEDIA_ROOT=tempfile.gettempdir())
    def setUp(self):
        with mock.patch('measuring.models.get_pdf_reporter'):
            self.pdf_report_distributor_dc = PdfReportFactory(
                creator__is_superuser=True
            )

            self.pdf_report_customer_x = PdfReportFactory(
                site_direction_names={
                    'N': 'Oak',
                    'W': 'Park',
                    'E': 'Main',
                    'S': 'Fourth'
                },
                author_logo=factory.django.ImageField(filename='logo.jpeg'),
                measurement__data_set=True
            )

        # short cuts
        self.superuser_distributor_dc = self.pdf_report_distributor_dc.creator
        self.measurement_customer_x = self.pdf_report_customer_x.measurement
        self.site_customer_x = self.measurement_customer_x.measuring_site
        self.user_customer_x = self.pdf_report_customer_x.creator
        self.customer_x = self.user_customer_x.organization

    def test_can_list_only_own_pdf_reports_if_caller_is_non_superuser(self):
        """
        Test that a non superuser can query only his own PDF reports
        """
        self.client.force_authenticate(self.user_customer_x)
        response = self.client.get_pdf_reports()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data), 1)

    def test_can_list_all_pdf_reports_if_caller_is_superuser(self):
        """
        Test that a super user can query all PDF reports
        """
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.get_pdf_reports()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data), 2)

    def test_pdf_report_listing_fields(self):
        """
        Test that the correct fields are set when listing all PDF reports
        """
        self.client.force_authenticate(self.user_customer_x)
        response = self.client.get_pdf_reports()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        exp_data = [{
            'id': self.pdf_report_customer_x.id,
            'url': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:reporting:pdf-report-detail',
                    kwargs={'pk': self.pdf_report_customer_x.pk}
                )
            ),
            'creator': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:accounts:user-detail',
                    kwargs={'pk': self.user_customer_x.pk}
                )
            ),
            'owner': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:organizations:customer-detail',
                    kwargs={'pk': self.customer_x.pk}
                )
            ),
            'created_at': self.pdf_report_customer_x.created_at.isoformat().replace(
                '+00:00', 'Z'),
            'measurement': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:measuring:measurement-detail',
                    kwargs={'pk': self.measurement_customer_x.pk}
                )
            ),
            'report_file': response.wsgi_request.build_absolute_uri(
                self.pdf_report_customer_x.report_file.url
            ),
        }]
        self.assertEqual(response.data, exp_data, (response.data, exp_data))

    def test_can_get_own_pdf_report_if_caller_is_not_superuser(self):
        """
        Test that a non super user can query one of his own PDF reports
        """
        self.client.force_authenticate(self.user_customer_x)
        response = self.client.get_pdf_report(self.pdf_report_customer_x.id)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_can_not_get_foreign_pdf_report_if_caller_is_not_superuser(self):
        """
        Test that a non super user can not query one of a foreign owner's PDF report
        """
        self.client.force_authenticate(self.user_customer_x)
        response = self.client.get_pdf_report(self.pdf_report_distributor_dc.id)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    def test_can_get_foreign_pdf_report_if_caller_is_superuser(self):
        """
        Test that a super user can query one of a foreign owner's PDF report
        """
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.get_pdf_report(self.pdf_report_customer_x.id)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_pdf_report_detail_fields(self):
        """
        Test that the correct fields are set when querying a PDF report
        """
        self.client.force_authenticate(self.user_customer_x)
        response = self.client.get_pdf_report(self.pdf_report_customer_x.id)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        exp_data = {
            'id': self.pdf_report_customer_x.id,
            'url': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:reporting:pdf-report-detail',
                    kwargs={'pk': self.pdf_report_customer_x.pk}
                )
            ),
            'creator': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:accounts:user-detail',
                    kwargs={'pk': self.user_customer_x.pk}
                )
            ),
            'owner': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:organizations:customer-detail',
                    kwargs={'pk': self.customer_x.pk}
                )
            ),
            'created_at': self.pdf_report_customer_x.created_at.isoformat().replace(
                '+00:00', 'Z'),
            'measurement': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:measuring:measurement-detail',
                    kwargs={'pk': self.measurement_customer_x.pk}
                )
            ),
            'report_file': response.wsgi_request.build_absolute_uri(
                self.pdf_report_customer_x.report_file.url
            ),
            'config_timezone': self.pdf_report_customer_x.config_timezone,
            'config_start_date': self.pdf_report_customer_x.config_start_date.
                isoformat().replace('+00:00', 'Z'),
            'config_end_date': self.pdf_report_customer_x.config_end_date.
                isoformat().replace('+00:00', 'Z'),
            'config_start_time': self.pdf_report_customer_x.config_start_time.
                isoformat(),
            'config_end_time': self.pdf_report_customer_x.config_end_time.
                isoformat(),
            'config_time_interval': duration_string(datetime.timedelta(hours=1)),
            'config_vehicle_classes': None,
            'config_weekdays': self.pdf_report_customer_x.config_weekdays,
            'site_name': self.pdf_report_customer_x.site_name,
            # 'site_description': self.pdf_report_customer_x.site_description,
            'site_direction_names': self.pdf_report_customer_x.site_direction_names,
            'author_institution': self.pdf_report_customer_x.author_institution,
            # 'author_department': self.pdf_report_customer_x.author_department,
            'author_street': self.pdf_report_customer_x.author_street,
            'author_postal_code': self.pdf_report_customer_x.author_postal_code,
            'author_city': self.pdf_report_customer_x.author_city,
            # 'author_contact': self.pdf_report_customer_x.author_contact,
            'author_country': self.pdf_report_customer_x.author_country,
            'author_phone': self.pdf_report_customer_x.author_phone,
            'author_email': self.pdf_report_customer_x.author_email,
            'author_logo': response.wsgi_request.build_absolute_uri(
                self.pdf_report_customer_x.author_logo.url),
        }

        self.maxDiff = None
        self.assertDictEqual(response.data, exp_data)

    @override_settings(MEDIA_ROOT=tempfile.gettempdir())
    def test_create_pdf_report(self):
        """
        Test PDF report creation
        """

        # create logo for report
        pdf_report_customer_x_img = Image.new('RGB', size=(50, 50))
        pdf_report_customer_x_img_f = BytesIO()
        pdf_report_customer_x_img.save(pdf_report_customer_x_img_f, 'JPEG')
        pdf_report_customer_x_img_f.seek(0)
        author_logo_key = 'pdf_report_customer_x_img_f'
        cache.set(author_logo_key, pdf_report_customer_x_img_f.getvalue())

        self.client.force_authenticate(self.user_customer_x)

        config_timezone = 'Europe/Vienna'
        config_start_date = self.measurement_customer_x.data_start
        config_end_date = self.measurement_customer_x.data_end
        config_start_time = datetime.time.min
        config_end_time = datetime.time.max
        config_time_interval = datetime.timedelta(hours=2)
        config_weekdays = PdfReport.REPORT_WEEKDAY_WORKING_DAYS
        config_vehicle_classes = ['CAR', 'TRUCK']
        site_name = self.site_customer_x.name
        # site_description = 'Some description text'
        site_direction_names = {
            str(MeasuringObjectMultiDirection.N): 'Oak',
            str(MeasuringObjectMultiDirection.W): 'Park',
            str(MeasuringObjectMultiDirection.E): 'Main',
            str(MeasuringObjectMultiDirection.NE): 'Fourth'
        }

        # mock `django.utils.timezone.now` (use fixed date)
        created_at_dt = datetime.datetime(2018, 7, 10, tzinfo=pytz.utc)

        def create_report_file_side_effect(report):
            report.report_file = ContentFile('report data', 'report.pdf')

        with mock.patch.object(timezone, 'now', return_value=created_at_dt):
            with mock.patch.object(
                    PdfReport, 'create_report_file',
                    side_effect=create_report_file_side_effect, autospec=True) as create_report_file_mock:
                response = self.client.create_pdf_report(
                    measurement=reverse(
                        'v1:measuring:measurement-detail', kwargs={
                            'pk': self.measurement_customer_x.pk
                    }),
                    config_timezone=config_timezone,
                    config_start_date=config_start_date,
                    config_end_date=config_end_date,
                    config_start_time=config_start_time,
                    config_end_time=config_end_time,
                    config_time_interval=config_time_interval,
                    config_weekdays=config_weekdays,
                    config_vehicle_classes=config_vehicle_classes,
                    site_name=site_name,
                    # site_description=site_description,
                    site_direction_names=site_direction_names,
                    author_institution=self.customer_x.name,
                    author_email=self.user_customer_x.email,
                    author_logo_key=author_logo_key
                )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

        # check that file generation was called
        create_report_file_mock.assert_called_once()

        new_obj_qs = PdfReport.objects.filter(
            creator=self.user_customer_x,
            owner=self.customer_x,
            measurement=self.measurement_customer_x,
            config_timezone=config_timezone,
            config_start_date=config_start_date,
            config_end_date=config_end_date,
            config_start_time=config_start_time,
            config_end_time=config_end_time,
            config_time_interval=config_time_interval,
            config_weekdays=config_weekdays,
            config_vehicle_classes=config_vehicle_classes,
            site_name=site_name,
            # site_description=site_description,
            site_direction_names=site_direction_names,
            author_institution=self.customer_x.name,
            # author_department='',
            author_street='',
            author_postal_code='',
            author_city='',
            author_contact='',
            author_country='',
            author_phone='',
            author_email=self.user_customer_x.email,
        )
        self.assertTrue(new_obj_qs.exists(), msg=PdfReport.objects.values())
        report_obj = new_obj_qs[0]

        # check that author logo is correct file
        self.assertEqual(report_obj.author_logo.read(), pdf_report_customer_x_img_f.getvalue())
        report_obj.author_logo.close()

        exp_resp_data = {
            'id': report_obj.id,
            'url': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:reporting:pdf-report-detail',
                    kwargs={'pk': report_obj.pk}
                )
            ),
            'creator': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:accounts:user-detail',
                    kwargs={'pk': self.user_customer_x.pk}
                )
            ),
            'owner': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:organizations:customer-detail',
                    kwargs={'pk': self.customer_x.pk}
                )
            ),
            'created_at': report_obj.created_at.isoformat().replace(
                '+00:00', 'Z'),
            'measurement': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:measuring:measurement-detail',
                    kwargs={'pk': self.measurement_customer_x.pk}
                )
            ),
            'report_file': response.wsgi_request.build_absolute_uri(
                report_obj.report_file.url
            ),
            'config_timezone': report_obj.config_timezone,
            'config_start_date': report_obj.config_start_date.isoformat().replace(
                '+00:00', 'Z'),
            'config_end_date': report_obj.config_end_date.isoformat().replace(
                '+00:00', 'Z'),
            'config_start_time': report_obj.config_start_time.isoformat(),
            'config_end_time': report_obj.config_end_time.isoformat(),
            'config_weekdays': report_obj.config_weekdays,
            'config_time_interval': duration_string(report_obj.config_time_interval),
            'config_vehicle_classes': report_obj.config_vehicle_classes,
            'site_name': report_obj.site_name,
            # 'site_description': report_obj.site_description,
            'site_direction_names': report_obj.site_direction_names,
            'author_institution': report_obj.author_institution,
            # 'author_department': report_obj.author_department,
            'author_street': report_obj.author_street,
            'author_postal_code': report_obj.author_postal_code,
            'author_city': report_obj.author_city,
            # 'author_contact': report_obj.author_contact,
            'author_country': report_obj.author_country,
            'author_phone': report_obj.author_phone,
            'author_email': report_obj.author_email,
            'author_logo': response.wsgi_request.build_absolute_uri(
                report_obj.author_logo.url
            ),
        }

        self.maxDiff = None
        self.assertDictEqual(response.data, exp_resp_data)

    def test_update_is_forbidden(self):
        """
        Test that HTTP PUT is forbidden
        """
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.update_pdf_report(self.pdf_report_distributor_dc.id)
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED, response.data)

    def test_change_is_forbidden(self):
        """
        Test that HTTP PATCH is forbidden
        """
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.change_pdf_report(self.pdf_report_distributor_dc.id)
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED, response.data)

    def test_delete_is_forbidden(self):
        """
        Test that HTTP DELETE is forbidden
        """
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.delete_pdf_report(self.pdf_report_distributor_dc.id)
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED, response.data)

    def test_upload_pdf_report_logo(self):
        """
        Test uploading a logo for the PDF report
        """
        self.client.force_authenticate(self.user_customer_x)

        pdf_report_customer_x_img = Image.new('RGB', size=(50, 50))
        pdf_report_customer_x_img_f = BytesIO()
        pdf_report_customer_x_img.save(pdf_report_customer_x_img_f, 'JPEG')
        pdf_report_customer_x_img_f.seek(0)

        response = self.client.upload_report_logo(File(
            pdf_report_customer_x_img_f, name='report_logo.jpg'))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(cache.get(response.data['key']), pdf_report_customer_x_img_f.getvalue())


class XlsReportingAPITests(TestCase):
    client_class = ReportingAPIClient

    @override_settings(MEDIA_ROOT=tempfile.gettempdir())
    def setUp(self):
        with mock.patch('measuring.models.get_xls_reporter'):
            self.xls_report_distributor_dc = XlsReportFactory(
                creator__is_superuser=True
            )

            self.xls_report_customer_x = XlsReportFactory(
                site_direction_names={
                    'N': 'Oak',
                    'W': 'Park',
                    'E': 'Main',
                    'S': 'Fourth'
                },
                measurement__data_set=True
            )

        # short cuts
        self.superuser_distributor_dc = self.xls_report_distributor_dc.creator
        self.measurement_customer_x = self.xls_report_customer_x.measurement
        self.site_customer_x = self.measurement_customer_x.measuring_site
        self.user_customer_x = self.xls_report_customer_x.creator
        self.customer_x = self.user_customer_x.organization

    def test_can_list_only_own_xls_reports_if_caller_is_non_superuser(self):
        """
        Test that a non superuser can query only his own XLS reports
        """
        self.client.force_authenticate(self.user_customer_x)
        response = self.client.get_xls_reports()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data), 1)

    def test_can_list_all_xls_reports_if_caller_is_superuser(self):
        """
        Test that a super user can query all XLS reports
        """
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.get_xls_reports()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data), 2)

    def test_xls_report_listing_fields(self):
        """
        Test that the correct fields are set when listing all XLS reports
        """
        self.client.force_authenticate(self.user_customer_x)
        response = self.client.get_xls_reports()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        exp_data = [{
            'id': self.xls_report_customer_x.id,
            'url': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:reporting:xls-report-detail',
                    kwargs={'pk': self.xls_report_customer_x.pk}
                )
            ),
            'creator': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:accounts:user-detail',
                    kwargs={'pk': self.user_customer_x.pk}
                )
            ),
            'owner': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:organizations:customer-detail',
                    kwargs={'pk': self.customer_x.pk}
                )
            ),
            'created_at': self.xls_report_customer_x.created_at.isoformat().replace(
                '+00:00', 'Z'),
            'measurement': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:measuring:measurement-detail',
                    kwargs={'pk': self.measurement_customer_x.pk}
                )
            ),
            'report_file': response.wsgi_request.build_absolute_uri(
                self.xls_report_customer_x.report_file.url
            ),
        }]
        self.assertEqual(response.data, exp_data, (response.data, exp_data))

    def test_can_get_own_xls_report_if_caller_is_not_superuser(self):
        """
        Test that a non super user can query one of his own XLS reports
        """
        self.client.force_authenticate(self.user_customer_x)
        response = self.client.get_xls_report(self.xls_report_customer_x.id)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_can_not_get_foreign_xls_report_if_caller_is_not_superuser(self):
        """
        Test that a non super user can not query one of a foreign owner's XLS report
        """
        self.client.force_authenticate(self.user_customer_x)
        response = self.client.get_xls_report(self.xls_report_distributor_dc.id)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, response.data)

    def test_can_get_foreign_xls_report_if_caller_is_superuser(self):
        """
        Test that a super user can query one of a foreign owner's XLS report
        """
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.get_xls_report(self.xls_report_customer_x.id)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_xls_report_detail_fields(self):
        """
        Test that the correct fields are set when querying a XLS report
        """
        self.client.force_authenticate(self.user_customer_x)
        response = self.client.get_xls_report(self.xls_report_customer_x.id)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        exp_data = {
            'id': self.xls_report_customer_x.id,
            'url': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:reporting:xls-report-detail',
                    kwargs={'pk': self.xls_report_customer_x.pk}
                )
            ),
            'creator': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:accounts:user-detail',
                    kwargs={'pk': self.user_customer_x.pk}
                )
            ),
            'owner': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:organizations:customer-detail',
                    kwargs={'pk': self.customer_x.pk}
                )
            ),
            'created_at': self.xls_report_customer_x.created_at.isoformat().replace(
                '+00:00', 'Z'),
            'measurement': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:measuring:measurement-detail',
                    kwargs={'pk': self.measurement_customer_x.pk}
                )
            ),
            'report_file': response.wsgi_request.build_absolute_uri(
                self.xls_report_customer_x.report_file.url
            ),
            'config_timezone': self.xls_report_customer_x.config_timezone,
            'config_start_date': self.xls_report_customer_x.config_start_date.
                isoformat().replace('+00:00', 'Z'),
            'config_end_date': self.xls_report_customer_x.config_end_date.
                isoformat().replace('+00:00', 'Z'),
            'config_start_time': self.xls_report_customer_x.config_start_time.
                isoformat(),
            'config_end_time': self.xls_report_customer_x.config_end_time.
                isoformat(),
            'config_time_interval': duration_string(datetime.timedelta(hours=1)),
            'config_vehicle_classes': None,
            'config_weekdays': self.xls_report_customer_x.config_weekdays,
            'site_name': self.xls_report_customer_x.site_name,
            # 'site_description': self.xls_report_customer_x.site_description,
            'site_direction_names': self.xls_report_customer_x.site_direction_names,
            'author_institution': self.xls_report_customer_x.author_institution,
            'author_logo': None,
            # 'author_department': self.xls_report_customer_x.author_department,
            'author_street': self.xls_report_customer_x.author_street,
            'author_postal_code': self.xls_report_customer_x.author_postal_code,
            'author_city': self.xls_report_customer_x.author_city,
            # 'author_contact': self.xls_report_customer_x.author_contact,
            'author_country': self.xls_report_customer_x.author_country,
            'author_phone': self.xls_report_customer_x.author_phone,
            'author_email': self.xls_report_customer_x.author_email,
        }

        self.maxDiff = None
        self.assertDictEqual(response.data, exp_data)

    @override_settings(MEDIA_ROOT=tempfile.gettempdir())
    def test_create_xls_report(self):
        """
        Test XLS report creation
        """
        self.client.force_authenticate(self.user_customer_x)

        config_timezone = 'Europe/Vienna'
        config_start_date = self.measurement_customer_x.data_start
        config_end_date = self.measurement_customer_x.data_end
        config_start_time = datetime.time.min
        config_end_time = datetime.time.max
        config_time_interval = datetime.timedelta(hours=2)
        config_weekdays = PdfReport.REPORT_WEEKDAY_WORKING_DAYS
        config_vehicle_classes = ['CAR', 'TRUCK']
        site_name = self.site_customer_x.name
        # site_description = 'Some description text'
        site_direction_names = {
            str(MeasuringObjectMultiDirection.N): 'Oak',
            str(MeasuringObjectMultiDirection.W): 'Park',
            str(MeasuringObjectMultiDirection.E): 'Main',
            str(MeasuringObjectMultiDirection.NE): 'Fourth'
        }

        # mock `django.utils.timezone.now` (use fixed date)
        created_at_dt = datetime.datetime(2018, 7, 10, tzinfo=pytz.utc)

        def create_report_file_side_effect(report):
            report.report_file = ContentFile('report data', 'report.xls')

        with mock.patch.object(timezone, 'now', return_value=created_at_dt):
            with mock.patch.object(
                    XlsReport, 'create_report_file',
                    side_effect=create_report_file_side_effect, autospec=True) as create_report_file_mock:
                response = self.client.create_xls_report(
                    measurement=reverse(
                        'v1:measuring:measurement-detail', kwargs={
                            'pk': self.measurement_customer_x.pk
                    }),
                    config_timezone=config_timezone,
                    config_start_date=config_start_date,
                    config_end_date=config_end_date,
                    config_start_time=config_start_time,
                    config_end_time=config_end_time,
                    config_time_interval=config_time_interval,
                    config_weekdays=config_weekdays,
                    config_vehicle_classes=config_vehicle_classes,
                    site_name=site_name,
                    # site_description=site_description,
                    site_direction_names=site_direction_names,
                    author_institution=self.customer_x.name,
                    author_email=self.user_customer_x.email
                )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

        # check that file generation was called
        create_report_file_mock.assert_called_once()

        new_obj_qs = XlsReport.objects.filter(
            creator=self.user_customer_x,
            owner=self.customer_x,
            measurement=self.measurement_customer_x,
            config_timezone=config_timezone,
            config_start_date=config_start_date,
            config_end_date=config_end_date,
            config_start_time=config_start_time,
            config_end_time=config_end_time,
            config_time_interval=config_time_interval,
            config_weekdays=config_weekdays,
            config_vehicle_classes=config_vehicle_classes,
            site_name=site_name,
            # site_description=site_description,
            site_direction_names=site_direction_names,
            author_institution=self.customer_x.name,
            # author_department='',
            author_street='',
            author_postal_code='',
            author_city='',
            author_contact='',
            author_country='',
            author_phone='',
            author_email=self.user_customer_x.email,
        )
        self.assertTrue(new_obj_qs.exists(), msg=XlsReport.objects.values())
        report_obj = new_obj_qs[0]

        exp_resp_data = {
            'id': report_obj.id,
            'url': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:reporting:xls-report-detail',
                    kwargs={'pk': report_obj.pk}
                )
            ),
            'creator': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:accounts:user-detail',
                    kwargs={'pk': self.user_customer_x.pk}
                )
            ),
            'owner': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:organizations:customer-detail',
                    kwargs={'pk': self.customer_x.pk}
                )
            ),
            'created_at': report_obj.created_at.isoformat().replace(
                '+00:00', 'Z'),
            'measurement': response.wsgi_request.build_absolute_uri(
                reverse(
                    'v1:measuring:measurement-detail',
                    kwargs={'pk': self.measurement_customer_x.pk}
                )
            ),
            'report_file': response.wsgi_request.build_absolute_uri(
                report_obj.report_file.url
            ),
            'config_timezone': report_obj.config_timezone,
            'config_start_date': report_obj.config_start_date.isoformat().replace(
                '+00:00', 'Z'),
            'config_end_date': report_obj.config_end_date.isoformat().replace(
                '+00:00', 'Z'),
            'config_start_time': report_obj.config_start_time.isoformat(),
            'config_end_time': report_obj.config_end_time.isoformat(),
            'config_weekdays': report_obj.config_weekdays,
            'config_time_interval': duration_string(report_obj.config_time_interval),
            'config_vehicle_classes': report_obj.config_vehicle_classes,
            'site_name': report_obj.site_name,
            # 'site_description': report_obj.site_description,
            'site_direction_names': report_obj.site_direction_names,
            'author_institution': report_obj.author_institution,
            'author_logo': None,
            # 'author_department': report_obj.author_department,
            'author_street': report_obj.author_street,
            'author_postal_code': report_obj.author_postal_code,
            'author_city': report_obj.author_city,
            # 'author_contact': report_obj.author_contact,
            'author_country': report_obj.author_country,
            'author_phone': report_obj.author_phone,
            'author_email': report_obj.author_email
        }

        self.maxDiff = None
        self.assertDictEqual(response.data, exp_resp_data)

    def test_update_is_forbidden(self):
        """
        Test that HTTP PUT is forbidden
        """
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.update_xls_report(self.xls_report_distributor_dc.id)
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED, response.data)

    def test_change_is_forbidden(self):
        """
        Test that HTTP PATCH is forbidden
        """
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.change_xls_report(self.xls_report_distributor_dc.id)
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED, response.data)

    def test_delete_is_forbidden(self):
        """
        Test that HTTP DELETE is forbidden
        """
        self.client.force_authenticate(self.superuser_distributor_dc)
        response = self.client.delete_xls_report(self.xls_report_distributor_dc.id)
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED, response.data)
