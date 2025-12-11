from __future__ import print_function

import json
import time
import typing
from amazon_kclpy import kcl
from amazon_kclpy.v3 import processor

from measuring.importing.argos_permanent import import_streamed_counting_results
from measuring.utils.datastructures import KinesisDataEntry


# TODO: Also verify if sentry supresses exceptions if sampling rate is not 1


class RecordProcessor(processor.RecordProcessorBase):
    """
    A RecordProcessor processes data from a shard in a stream. Its methods will be called with this pattern:

    * initialize will be called once
    * process_records will be called zero or more times
    * shutdown will be called if this MultiLangDaemon instance loses the lease to this shard, or the shard ends due
        a scaling change.

    **Important:** Technically, the shards don't need to be processed in a sorting order in this phase of the pipeline
    since the data already contains timestamps.
    """

    def __init__(self, logger):
        self._logger = logger
        self._SLEEP_SECONDS = 5
        self._CHECKPOINT_RETRIES = 5
        self._largest_seq: typing.Tuple[typing.Optional[int], typing.Optional[int]] = (
            None,
            None,
        )

    def initialize(self, initialize_input):
        """
        Called once by a KCLProcess before any calls to process_records

        :param amazon_kclpy.messages.InitializeInput initialize_input: Information about the lease that this record
            processor has been assigned.
        """
        self._largest_seq = (None, None)
        self._last_checkpoint_time = time.time()

    def checkpoint(self, checkpointer, sequence_number=None, sub_sequence_number=None):
        """
        Checkpoints with retries on retryable exceptions.

        :param amazon_kclpy.kcl.Checkpointer checkpointer: the checkpointer provided to either process_records
            or shutdown
        :param str or None sequence_number: the sequence number to checkpoint at.
        :param int or None sub_sequence_number: the sub sequence number to checkpoint at.
        """
        for n in range(0, self._CHECKPOINT_RETRIES):
            try:
                checkpointer.checkpoint(sequence_number, sub_sequence_number)
                self._logger.debug(
                    "Checkpoint seq number %s and sub seq number %s",
                    sequence_number,
                    sub_sequence_number,
                )
                return
            except kcl.CheckpointError as exc:
                if "ShutdownException" == exc.value:
                    # A ShutdownException indicates that this record processor should be shutdown. This is due to
                    # some failover event, exc.g. another MultiLangDaemon has taken the lease for this shard.
                    self._logger.warning(
                        "Encountered shutdown exception, skipping checkpoint"
                    )
                    return
                elif "ThrottlingException" == exc.value:
                    # A ThrottlingException indicates that one of our dependencies is over burdened, exc.g. too many
                    # dynamo writes. We will sleep temporarily to let it recover.
                    if self._CHECKPOINT_RETRIES - 1 == n:
                        self._logger.error(
                            f"Failed to checkpoint after {n} attempts, giving up.\n"
                        )
                        return
                    else:
                        self._logger.info(
                            "Was throttled while checkpointing, will attempt again in {s} seconds".format(
                                s=self._SLEEP_SECONDS
                            )
                        )
                elif "InvalidStateException" == exc.value:
                    self._logger.warning(
                        "MultiLangDaemon reported an invalid state while checkpointing.\n"
                    )
                else:  # Some other error
                    self._logger.warning(
                        "Encountered an error while checkpointing, error was {e}. Type: {te}.\n".format(
                            e=exc, te=type(exc)
                        )
                    )
            time.sleep(self._SLEEP_SECONDS)

    def should_update_sequence(self, sequence_number, sub_sequence_number):
        """
        Determines whether a new larger sequence number is available

        :param int sequence_number: the sequence number from the current record
        :param int sub_sequence_number: the sub-sequence number from the current record
        :return boolean: true if the largest sequence should be updated, false otherwise
        """
        return (
            self._largest_seq == (None, None)
            or sequence_number > self._largest_seq[0]
            or (
                sequence_number == self._largest_seq[0]
                and sub_sequence_number > self._largest_seq[1]
            )
        )

    def lease_lost(self, lease_lost_input):
        pass

    def shard_ended(self, shard_ended_input):
        self._logger.info("Shard ended")
        shard_ended_input.checkpointer.checkpoint()

    def shutdown_requested(self, shutdown_requested_input):
        self._logger.info("Shutdown requested")
        shutdown_requested_input.checkpointer.checkpoint()

    def process_records(self, process_records_input):
        """
        Called by a KCLProcess with a list of records to be processed and a checkpointer which accepts sequence numbers
        from the records to indicate where in the stream to checkpoint.

        TODO: [HIGH-PRIORITY] Sample the input data and create different test scenarios (for example when config does not arrive,
            when config, when correct measurement data arrives)
            - Measurement present
                - Objects present
                - Snapshot present
            - Config doesn't arrive
                - Fail right now
                - TBD
                    - Pass after the feature to save objects without configuration is made (might be discarded)
                    - OR pass into db

        :param amazon_kclpy.messages.ProcessRecordsInput process_records_input: the records, and metadata about the
            records.
        """
        data = {}
        try:
            for record in process_records_input.records:
                decoded_data = json.loads(record.binary_data)
                data_set_uuid = record.partition_key

                if data_set_uuid not in data:
                    data[data_set_uuid] = []

                # noinspection PyArgumentList
                data[data_set_uuid].append(KinesisDataEntry(**decoded_data))

                seq = int(record.sequence_number)
                sub_seq = record.sub_sequence_number
                if self.should_update_sequence(seq, sub_seq):
                    self._largest_seq = (seq, sub_seq)

            # Process in context of mytd now
            import_streamed_counting_results(data)

            # Checkpoint
            self.checkpoint(
                process_records_input.checkpointer,
                str(self._largest_seq[0]),
                self._largest_seq[1],
            )
        except Exception as exc:
            self._logger.exception(exc)
            raise
