# -*- coding: utf-8 -*-
from rest_framework import status
from rest_framework.exceptions import APIException, ErrorDetail

from measuring.exceptions import MeasuringException


class ConfigurationException(Exception):
    """Base class for configuration related exceptions"""


class MeasuringInstrumentArgosMissingProvision(ConfigurationException):
    """
    Raised when accessing the configuration of an ARGOS measuring instrument although
    the initial provision has not been completed yet
    """

    def __init__(self, measuring_instrument):
        self.measuring_instrument = measuring_instrument

        super().__init__("The device has not been provisioned yet.")


class MeasuringInstrumentRMSNotArgosDevice(ConfigurationException):
    """
    Raised when accessing the configuration of an ARGOS measuring instrument although
    the initial provision has not been completed yet
    """

    def __init__(self, measuring_instrument):
        self.measuring_instrument = measuring_instrument

        super().__init__("RMS Operations are only supported on ARGOS devices.")


class MeasuringInstrumentRMSNotSupported(ConfigurationException):
    """
    Raised when accessing the configuration of an ARGOS measuring instrument although
    the initial provision has not been completed yet
    """

    def __init__(self, measuring_instrument):
        self.measuring_instrument = measuring_instrument

        super().__init__("RMS Operations is not supported on this device.")


class MeasuringInstrumentConfigurationNotSupported(ConfigurationException):
    """
    Raised when configuration of an ARGOS measuring instrument is not supported, e.g. for
    PERMANENT devices.
    """

    def __init__(self, measuring_instrument):
        self.measuring_instrument = measuring_instrument

        super().__init__("Creating configurations for this instrument is not allowed.")


class MeasuringInstrumentProvisioningDataValidationError(MeasuringException):
    """Called when provisioning data is not as expected."""


class MeasuringInstrumentTeltonikaOperationError(MeasuringException):
    """Called when Teltonika operations fail."""

    def __init__(
        self, *args: object, phase_error_code: str = None, rms_error_code=None
    ) -> None:
        super().__init__(*args)
        self.phase_error_code = phase_error_code
        self.rms_error_code = rms_error_code


class TeltonikaOperationError(APIException):
    status_code = status.HTTP_502_BAD_GATEWAY
    default_message_template = "RMS Operation Failed.{phase_error_code}"
    default_code_template = "remote_{phase_error_code}"
    default_detail = default_message_template.format(phase_error_code="")
    default_code = default_code_template.format(phase_error_code="operation")

    def __init__(self, detail=None, code=None, phase_error_code: str = None):
        """Expects a snake_case string in phase_error_code"""
        super().__init__(detail, code)
        if phase_error_code:
            self.detail = ErrorDetail(
                detail
                or self.default_message_template.format(
                    phase_error_code=f"({phase_error_code})"
                ),
                code
                or self.default_code_template.format(phase_error_code=phase_error_code),
            )
