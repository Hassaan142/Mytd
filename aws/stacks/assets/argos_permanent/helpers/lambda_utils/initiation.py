import logging

from helpers.lambda_utils.event_source import LambdaEventSource
from helpers.lambda_utils.exceptions import InvalidEventSourceError

logger = logging.getLogger(f"lambda.{__name__}")


def determine_event_source(event: dict):
    if "Records" not in event:
        return

    event_source = event.get("Records", [{}])[0].get("eventSource", "not_present")
    try:
        return LambdaEventSource(event_source)
    except ValueError:
        raise InvalidEventSourceError(f"Event source {event_source} is invalid")


