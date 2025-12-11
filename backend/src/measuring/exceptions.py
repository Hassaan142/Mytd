# -*- coding: utf-8 -*-


class MeasuringException(Exception):
    """
    Base exception for measuring app
    """


class MeasuringTaskInfoException(Exception):
    """
    Base exception for measuring app
    """


class MeasurementDeleteRetryError(MeasuringException):
    """Called when there is a problem with deleting raw data files."""


class MeasuringInstrumentActivationMissingError(MeasuringException):
    """Called when instrument activation is missing."""


class MeasuringInstrumentQuotaExceededError(MeasuringException):
    """Called when instrument quota is exceeded."""


class MeasuringInstrumentFlatRateExpiredError(MeasuringException):
    """Called when instrument flat rate is expired."""


class MeasuringInstrumentFlatRateNotStartedYetError(MeasuringException):
    """Called when instrument flat rate is not started yet."""


class MeasuringInstrumentFlatRateExpiredQuotaExceededError(MeasuringException):
    """Called when instrument flat rate is expired and quota is exceeded."""


class MeasuringInstrumentFlatRateNotStartedYetQuotaExceededError(MeasuringException):
    """Called when instrument flat rate is not started yet and quota is exceeded."""


class MeasurementDataSourceException(MeasuringException):
    """Base exception for data sources"""

    def __init__(self, data_source, *args, **kwargs):
        self.data_source = data_source
        super().__init__(*args, **kwargs)


class ArgosMeasurementTrackCountingFailed(MeasurementDataSourceException):
    """
    Raised when track counting file is broken
    """

    def __str__(self):
        return (
            "Running track counting failed on ARGOS measurement data source"
            f" `{self.data_source}`."
        )


class MeasurementUploadException(MeasurementDataSourceException):
    """Base exception for uploads"""

    @property
    def upload(self):
        return self.data_source


class MeasurementUploadAlreadyExistsException(MeasurementUploadException):
    """
    Raised when measuring instrument and start time already exists
    """

    def __init__(self, upload, f, measuring_instrument, start, measurement_id):
        self.upload_f = f
        self.measuring_instrument = measuring_instrument
        self.start = start
        self.measurement_id = measurement_id
        super().__init__(upload)

    def __str__(self):
        return (
            f"Upload for {self.upload_f.name} with measuring instrument "
            f"{self.measuring_instrument} and start time {self.start} "
            f"already exists (ID: {self.measurement_id})."
        )


class ArgosMeasurementUploadTrackCountingFailed(
    MeasurementUploadException, ArgosMeasurementTrackCountingFailed
):
    """
    Raised when track counting file is broken
    """

    def __str__(self):
        return (
            "Running track counting failed on ARGOS measurement data source"
            f" `{self.data_source}`."
        )


class MeasurementUploadBrokenFileException(MeasurementUploadException):
    """
    Raised when file is broken
    """


class ArgosMeasurementUploadBrokenMotFileException(
    MeasurementUploadBrokenFileException
):
    """
    Raised when MOT file is broken
    """

    def __str__(self):
        return (
            f"Data can not be created on ARGOS measurement upload `{self.upload.name}` "
            "because the MOT file is broken."
        )


class ArgosMeasurementUploadBrokenCountingFileException(
    MeasurementUploadBrokenFileException
):
    """
    Raised when counting file is broken
    """

    def __str__(self):
        return (
            f"Data can not be created on ARGOS measurement upload `{self.upload.name}`"
            "because the counting file is broken."
        )


class ArgosMeasurementUploadBrokenConfigurationFileException(
    MeasurementUploadBrokenFileException
):
    """
    Raised when counting file is broken
    """

    def __str__(self):
        return (
            (
                "Data can not be created on ARGOS measurement upload"
                f" `{self.upload.name}`because the configuration file is broken."
            ),
        )


class MeasurementException(MeasuringException):
    def __init__(self, measurement):
        self.measurement = measurement
        super().__init__()


class MeasurementCreateDataSetMeasuringInstrumentAlreadyExistsException(
    MeasurementException
):
    def __init__(self, measurement, measuring_instrument):
        self.measuring_instrument = measuring_instrument
        super().__init__(measurement)

    def __str__(self):
        return (
            f"Can not create data set for measurement `{self.measurement}` (ID:"
            f" {self.measurement.id}) because data set with measuring instrument"
            f" `{self.measuring_instrument}` already exists."
        )


class ArgosMeasurementMergeDataSetsMeasurementTimesNotMatch(MeasurementException):
    def __init__(self, measurement, measurement_times):
        self.measurement_times = measurement_times
        super().__init__(measurement)

    def __str__(self):
        return (
            f"Can not merge data sets for measurement `{self.measurement}` "
            f"because measurement times `{self.measurement_times}`"
            "do not match."
        )
