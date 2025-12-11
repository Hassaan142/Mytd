#!env python
"""
Sample script that creates a stream and puts records to it.
Set the consumer's properties to have the same stream name to test.

python record_putter.py -s ArgosPermanentLiveFeedOut
"""
from __future__ import print_function

import os

import argparse
import dataclasses
import json
import random
import sys
import time
import typing

import boto3


@dataclasses.dataclass
class Partition:
    partition_key: str
    message_number: int = 0

    def message_sent(self):
        self.message_number += 1


@dataclasses.dataclass
class PutterConfig:
    original_period: int
    concurrent_partitions: int
    period: int = 3
    partitions: list = dataclasses.field(default_factory=list)

    @property
    def put_randomly(self):
        return self.original_period == -1

    def update_random_period(self):
        self.period = random.randint(1, 5)

    def create_partitions(self):
        self.partitions = [
            Partition(partition_key=str(index))
            for index in range(0, self.concurrent_partitions)
        ]


def wait_for_stream(kinesis, stream_name):
    """
    Wait for the provided stream to become active.
    :type kinesis: Kinesis.Client
    :param kinesis: A low-level client representing Amazon Kinesis
    :type stream_name: str
    :param stream_name: The name of a stream.
    """
    SLEEP_TIME_SECONDS = 3
    status = get_stream_status(kinesis, stream_name)
    while status != "ACTIVE":
        print(
            "{stream_name} has status: {status}, sleeping for {secs} seconds".format(
                stream_name=stream_name, status=status, secs=SLEEP_TIME_SECONDS
            )
        )
        time.sleep(SLEEP_TIME_SECONDS)  # sleep for 3 seconds
        status = get_stream_status(kinesis, stream_name)


def get_stream_status(kinesis, stream_name):
    """
    Query this provided connection object for the provided stream's status.
    :type kinesis: Kinesis.Client
    :param kinesis: A connection to Amazon Kinesis
    :type stream_name: str
    :param stream_name: The name of a stream.
    :rtype: str
    :return: The stream's status
    """
    r = kinesis.describe_stream(StreamName=stream_name)
    description = r.get("StreamDescription")
    return description.get("StreamStatus")


def prepare_data(message: int, key: str):
    return json.dumps({"payload": message, "key": key})


def put_words_in_stream(kinesis, stream_name, partitions: typing.List[Partition]):
    """
    Put each word in the provided list of words into the stream.
    """
    for partition in partitions:
        try:
            kinesis.put_record(
                StreamName=stream_name,
                Data=prepare_data(partition.message_number, partition.partition_key),
                PartitionKey=partition.partition_key,
            )
            print(
                f"Put message: {partition.message_number} of key: {partition.partition_key}"
            )
            partition.message_sent()
        except Exception as exc:
            sys.stderr.write(
                f"Encountered an exception while trying to put a word: {partition.message_number}"
                f" of key: {partition.partition_key} exception was: {exc}"
            )


def put_words_in_stream_periodically(conn, stream_name, config: PutterConfig):
    """
    Puts words into a stream, then waits for the period to elapse then puts the words in again. There is no strict
    guarantee about how frequently we put each word into the stream, just that we will wait between iterations.
    """
    while True:
        put_words_in_stream(conn, stream_name, config.partitions)
        print(
            "Sleeping for {period_seconds} seconds".format(period_seconds=config.period)
        )
        time.sleep(config.period)
        config.update_random_period()


if __name__ == "__main__":
    parser = argparse.ArgumentParser("""Puts words into a stream.""")
    parser.add_argument(
        "-s",
        "--stream",
        dest="stream_name",
        default=os.environ.get("STREAM_NAME"),
        help="The stream you'd like to put to. Leave empty to take the stream name from env",
    )
    parser.add_argument(
        "-r",
        "--regionName",
        "--region",
        dest="region",
        default="eu-central-1",
        help="The region you'd like to make this stream in. Default is 'eu-central-1'",
    )
    parser.add_argument(
        "-p",
        "--period",
        dest="period",
        type=int,
        default=-1,
        help="Period for putting words into the stream in SECONDS. -1 to randomly choose period. Default = -1",
    )
    parser.add_argument(
        "-c",
        "--concurrent-partitions",
        dest="concurrent_partitions",
        type=int,
        default=3,
        help="Number of partitions to send data to at a time",
    )

    args = parser.parse_args()
    kinesis_stream_name = args.stream_name

    print(
        "Connecting to stream: {s} in {r}".format(s=kinesis_stream_name, r=args.region)
    )
    kinesis_client = boto3.client("kinesis", region_name=args.region)

    try:
        status = get_stream_status(kinesis_client, kinesis_stream_name)
        if "DELETING" == status:
            print(
                "The stream: {s} is being deleted, please rerun the script.".format(
                    s=kinesis_stream_name
                )
            )
            sys.exit(1)
    except:
        # Assuming it doesn't exist, so creat a new one
        kinesis_client.create_stream(
            StreamName=kinesis_stream_name,
            StreamModeDetails={"StreamMode": "ON_DEMAND"},
        )
        wait_for_stream(kinesis_client, kinesis_stream_name)

    # Now the stream should exist
    putter_config = PutterConfig(
        original_period=args.period, concurrent_partitions=args.concurrent_partitions
    )
    putter_config.create_partitions()
    put_words_in_stream_periodically(kinesis_client, kinesis_stream_name, putter_config)
