class LambdaFunctionBaseException(Exception):
    pass


class InvalidEventSourceError(LambdaFunctionBaseException):
    pass


class ImproperlyConfiguredLambdaConfiguration(LambdaFunctionBaseException):
    """When the LambdaConfiguration class can't determine a critical attribute"""

    pass


class ImproperlyConfiguredEventSourceConfigurationError(LambdaFunctionBaseException):
    """When the configuration of LambdaEventSource enum.Enum class is improper"""

    pass


class DataEventBeforeConfigurationError(LambdaFunctionBaseException):
    pass
