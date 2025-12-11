import enum
import typing

from helpers.lambda_utils.event_extractors import (
    KinesisDataExtractor,
    SQSDataExtractor,
    EventContentHandler,
)
from helpers.lambda_utils.exceptions import (
    ImproperlyConfiguredEventSourceConfigurationError,
)
from helpers.lambda_utils.lambda_config import LambdaConfiguration
from helpers.lambda_utils.lambda_handlers import handle_kinesis, handle_sqs


class LambdaEventSource(str, enum.Enum):
    KINESIS = "aws:kinesis"
    SQS = "aws:sqs"

    @classmethod
    def _data_extractors(
        cls,
    ) -> typing.Dict[
        str, typing.Type[typing.Union[KinesisDataExtractor, SQSDataExtractor]]
    ]:
        return {
            "aws:kinesis": KinesisDataExtractor,
            "aws:sqs": SQSDataExtractor,
        }

    @classmethod
    def _lambda_handlers(
        cls,
    ) -> typing.Dict[str, typing.Callable]:
        return {
            "aws:kinesis": handle_kinesis,
            "aws:sqs": handle_sqs,
        }

    def extract_data(self, event):
        if self.value not in self.__class__._data_extractors():
            raise ImproperlyConfiguredEventSourceConfigurationError(
                f"Data extractors config is missing config for '{self.value}'"
            )
        return self.__class__._data_extractors()[self.value].extract_data(event)

    def execute_lambda_handler(
        self,
        content_handler: EventContentHandler,
        lambda_config: LambdaConfiguration,
        **debug_kwargs,
    ):
        if self.value not in self.__class__._data_extractors():
            raise ImproperlyConfiguredEventSourceConfigurationError(
                f"Lambda handlers config is missing config for '{self.value}'"
            )
        return self.__class__._lambda_handlers()[self.value](
            content_handler=content_handler, lambda_config=lambda_config, **debug_kwargs
        )
