import logging
import os

import sentry_sdk
from sentry_sdk.integrations.aws_lambda import AwsLambdaIntegration

from helpers.lambda_utils.event_extractors import EventContentHandler
from helpers.lambda_utils.event_source import LambdaEventSource
from helpers.lambda_utils.initiation import determine_event_source
from helpers.lambda_utils.lambda_config import LambdaConfiguration, get_bool_env

VERSION = "0.30"

_target_env = os.environ.get("TARGET_ENV") or "local"
_logging_level_env = os.environ.get("LAMBDA_LOGGING_LEVEL", "DEBUG").upper()
_is_lambda_function = get_bool_env("IS_LAMBDA_FUNCTION", False)
# TODO: Python version in track counting has been updated. Time to do the same for .python-version file here
if _is_lambda_function:
    sentry_sdk.init(
        dsn="https://e98b70c4e1e270a25e45d65adb083b55@o1140595.ingest.sentry.io/4506045918478336",
        integrations=[
            AwsLambdaIntegration(),
        ],
        traces_sample_rate=1.0,
        environment=_target_env,
    )

logger = logging.getLogger("lambda")
_logging_level = logging.getLevelName(_logging_level_env)
logger.setLevel(_logging_level)


def handler(
    event,
    context,
    debug=False,
    debug__output_dir="./",
    debug__output_to_file=False,
    debug__ignore_localstack=False,
):
    event_source: LambdaEventSource = determine_event_source(event)
    logger.info(
        f"**Initiating. Lambda Function Version: {VERSION}. Event Source: {event_source.value}**"
    )

    lambda_config = LambdaConfiguration(debug=debug)

    # Unserialize data from Kinesis or SQS
    content_handler: EventContentHandler = event_source.extract_data(event=event)

    # Stop function if no data found
    if not content_handler.has_data:
        return "No records"

    return event_source.execute_lambda_handler(
        content_handler=content_handler,
        lambda_config=lambda_config,
        debug=debug,
        debug__output_dir=debug__output_dir,
        debug__output_to_file=debug__output_to_file,
        debug__ignore_localstack=debug__ignore_localstack,
    )
