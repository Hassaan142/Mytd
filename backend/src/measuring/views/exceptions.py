# -*- coding: utf-8 -*-

from django.utils.translation import gettext_lazy as _

from rest_framework.exceptions import ValidationError


class MeasurementUploadAlreadyExistsValidationError(ValidationError):
    default_detail = _('Upload already exists.')
    default_code = 'upload_already_exists'

    def __init__(self, upload_file, existing_upload_data, measurement_type, measurement_id, *args, **kwargs):
        self.upload_file = upload_file
        self.existing_upload_data = existing_upload_data
        # maybe determining the type by querying the Measurement from the DB would make for a simpler api
        # but at this point I don't think two additional LoC is worth the time an addition query would take 
        self.measurement_type = measurement_type 
        self.measurement_id = measurement_id
        super().__init__(*args, **kwargs)

    def get_full_details(self):
        details = super().get_full_details()
        details[0]['file'] = self.upload_file.name
        details[0]['measurement_type'] = self.measurement_type
        details[0]['measurement_id'] = self.measurement_id
        details[0]['upload'] = self.existing_upload_data
        return details
