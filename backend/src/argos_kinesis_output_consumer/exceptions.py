class RecordProcessorException(Exception):
    """Base application level exception for the record processor"""


class RecordProcessorConfigurationMissingException(RecordProcessorException):
    """Raised when receiving records for a measurement that is not being created yet and
    the records do not include a configuration record"""
