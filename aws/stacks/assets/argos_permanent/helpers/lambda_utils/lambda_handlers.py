import hashlib
import json
import logging
import os
import time
import typing

import boto3
from track_counting.component.counting_state import CountingState
from track_counting.loaders.config_file_loader import ConfigFileLoader
from track_counting.passage_track_counting import PassageTrackCounting
from track_counting.settings import MEASUREMENT_TYPE_TRAFFIC
from track_counting.track_counting import get_counting_state, generate_data_block

from helpers.lambda_utils.datastructures import EventData, MeasurementSortingState
from helpers.lambda_utils.event_extractors import EventContentHandler
from helpers.lambda_utils.exceptions import DataEventBeforeConfigurationError
from helpers.lambda_utils.lambda_config import LambdaConfiguration

logger = logging.getLogger(f"lambda.{__name__}")


def count_tracks(
    measurement_id: str,
    device_id: str,
    counting_state: CountingState,
    event_count: int,
    event: EventData = None,
) -> typing.Tuple[typing.List[str], CountingState]:
    counting = PassageTrackCounting(counting_state=counting_state)

    if event.is_stop_event:
        logger.info(f"Finalizing measurement {measurement_id} of device {device_id}.")
    elif event.is_start_event:
        logger.info(
            f"Initiating counting state for {measurement_id} of device {device_id}"
        )

    start_time = time.time()
    results = list(counting.process_event(event.proto_event))
    end_time = time.time() - start_time

    # Collect and pass data
    counting_rows = [
        str(passage.get_count_info())
        for result in results
        for passage in result.passages
    ]

    logger.debug(
        "Found {rc} passages in {et}s. (Tracks: {tc}, Sequence: {seq}, Event Number: {en}, Type:{tp})".format(
            rc=len(counting_rows),
            et=round(end_time, 2),
            tc=len(event.proto_event.tracks) if event.is_data_event else "N/A",
            seq=event.sequence,
            en=event_count,
            tp=event.event_type,
        )
    )

    return counting_rows, counting.counting_state


def handle_kinesis(
    content_handler: EventContentHandler,
    lambda_config: LambdaConfiguration,
    **debug_kwargs,
):
    content_handler.initialize_sorting_states(
        lambda_config=lambda_config, **debug_kwargs
    )
    # Log some data before processing and deduplication
    logger.info(
        f"**Received total {content_handler.total_proto_events_count} proto events across "
        f"{len(content_handler.measurement_list)} measurements before deduplication and continuity verification.**"
    )

    # Sort measurement data
    content_handler.sort_events()
    content_handler.verify_continuity()
    # Log some data
    logger.info(
        f"**Will process total {content_handler.total_proto_events_count} proto events across "
        f"{len(content_handler.measurement_list)} measurements after deduplication and continuity verification.**"
    )
    content_handler.send_messages_to_sqs()

    logger.info("**Shelving states**")
    content_handler.shelve_measurement_states()
    logger.info("**BATCH PROCESSED SUCCESSFULLY**")
    return 200


def handle_sqs(
    content_handler: EventContentHandler,
    lambda_config: LambdaConfiguration,
    **debug_kwargs,
):
    content_handler.initialize_processing_states(
        lambda_config=lambda_config, **debug_kwargs
    )

    # Process proto events
    event_count = 0
    for measurement_data in content_handler.measurement_list:
        last_event_measurement_start_timestamp = (
            measurement_data.processing_state.last_event_measurement_start_timestamp
        )
        last_event_sequence = measurement_data.processing_state.last_event_sequence

        if measurement_data.events:
            logger.info(
                f"Processing event sequence {measurement_data.events[0].sequence} to "
                f"{measurement_data.events[-1].sequence}"
            )
        for e in measurement_data.events:
            event_count += 1
            event: EventData = e  # Type helping for devs
            current_event_measurement_start_timestamp = event.measurement_start
            current_event_sequence = event.sequence

            # Update last event timestamp and event_id. It's fine to do this here since this is not going to the state
            last_event_measurement_start_timestamp = (
                current_event_measurement_start_timestamp
            )
            last_event_sequence = current_event_sequence

            # Process event
            if event.is_start_event:
                measurement_data.processing_state.create_counting_meta(
                    start_event=event.proto_event
                )
                _, measurement_data.processing_state.counting_state = count_tracks(
                    measurement_id=measurement_data.measurement_id,
                    device_id=measurement_data.device_id,
                    counting_state=get_counting_state(
                        config=ConfigFileLoader(
                            file=None, measurement_type=MEASUREMENT_TYPE_TRAFFIC
                        ),
                        track_joining=True,
                        magnetic_port_lines=True,
                    ),
                    event=event,
                    event_count=event_count,
                )
                measurement_data.add_measurement_start_data(
                    configuration=measurement_data.processing_state.counting_state.measurement_config,
                    meta=measurement_data.processing_state.counting_meta,
                    snapshot_image=event.proto_event.snapshot_image,
                )
            elif event.is_data_event or event.is_stop_event:
                if (
                    not measurement_data.processing_state.counting_state
                    or not measurement_data.processing_state.counting_state.measurement_config
                ):
                    # Later, we might implement a function-disabling or sqs filtering logic for error measurements
                    code = "data_event_before_counting_state_initialized"
                    measurement_data.processing_state.update_error_details(
                        code=code,
                        current_event_sequence=current_event_sequence,
                        current_event_measurement_start_timestamp=current_event_measurement_start_timestamp,
                    )
                    logger.error(
                        "Counting state not found in measurement but AnalysisDataEvent received!.",
                        extra={
                            "measurement_id": measurement_data.measurement_id,
                            "device_serial": measurement_data.device_id,
                            "current_event_sequence": current_event_sequence,
                            "current_event_measurement_start_timestamp": current_event_measurement_start_timestamp,
                            "total_error_events": measurement_data.processing_state.events_in_error,
                        },
                    )
                    continue

                (
                    found_passages,
                    measurement_data.processing_state.counting_state,
                ) = count_tracks(
                    device_id=measurement_data.device_id,
                    measurement_id=measurement_data.measurement_id,
                    event=event,
                    event_count=event_count,
                    counting_state=measurement_data.processing_state.counting_state,
                )
                measurement_data.add_found_passages(found_passages)
            if event.is_stop_event:
                measurement_data.add_measurement_end_data()
            if event.is_data_event and not len(event.proto_event.tracks):
                measurement_data.add_heartbeat_data()

        measurement_data.processing_state.last_event_measurement_start_timestamp = (
            last_event_measurement_start_timestamp
        )
        measurement_data.processing_state.last_event_sequence = last_event_sequence
        logger.info(
            f"Counting complete, found {len(measurement_data.outcomes)} results."
        )

    # Write output to Kinesis Stream
    logger.info(
        f"**Sending result data to kinesis stream: {lambda_config.kinesis_output_stream_name}**"
    )
    content_handler.send_outcomes_to_kinesis()

    # Write out to S3 if needed
    logger.info("**Uploading scheduled measurement events to S3**")
    content_handler.upload_events_to_s3()

    # Save counting states for reuse
    logger.info("**Shelving states**")
    content_handler.shelve_measurement_states()
    logger.info("**BATCH PROCESSED SUCCESSFULLY**")

    return 200
