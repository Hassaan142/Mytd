#!/usr/bin/env python3

"""
Example args:
ArgosPermanentRawMessages
"2024-03-13 10:00:00"
--max-records=2000
--max-retry=10
--data-type=RAW_PAYLOADS
--shard-id=shardId-000000000000
--device-id=ALP000002
--measurement-id=5849116e-e1fd-49b6-a4dd-cb453bec757b
--output-file=./ALP000002_turnich_2_payloads.json

"""

import argparse
import itertools
import json
import sys
from base64 import b64decode
from datetime import datetime
from operator import itemgetter

import boto3
import pytz
from dateutil.parser import parse
from google.protobuf.json_format import MessageToDict
from track_counting.component.serializers.proto_serializer import ProtoSerializer

# TODO: Create readme for scripts folder


class DateTimeEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, datetime):
            return obj.isoformat()
        return json.JSONEncoder.default(self, obj)


def get_records(
    stream_name,
    from_timestamp,
    max_records,
    max_retry_on_empty_records=1,
    shard_id=None,
    data_filter=None,
):
    client = boto3.client("kinesis")
    shards = (
        [shard_id]
        if shard_id
        else [
            shard["ShardId"]
            for shard in client.list_shards(StreamName=stream_name)["Shards"]
        ]
    )

    all_records = []
    if data_filter is None:
        data_filter = {}

    timestamp = parse(from_timestamp)

    for shard in shards:
        retry_counter = 0
        # Get the shard iterator
        shard_iterator = client.get_shard_iterator(
            StreamName=stream_name,
            ShardId=shard,
            ShardIteratorType="AT_TIMESTAMP",
            Timestamp=timestamp,
        )["ShardIterator"]

        # Fetch records
        record_count = 0
        while record_count < max_records:
            response = client.get_records(
                ShardIterator=shard_iterator,
                Limit=min([100, max_records - record_count]),
            )
            shard_iterator = response["NextShardIterator"]
            records = response["Records"]
            if not records:
                retry_counter += 1
                print(
                    f"Empty, retrying ({retry_counter}/{max_retry_on_empty_records})",
                    file=sys.stderr,
                )
                if retry_counter > max_retry_on_empty_records:
                    break
                continue

            retry_counter = 0

            for record in records:
                exclude_record = False
                data = json.loads(record["Data"].decode("utf-8"))
                for field, value in data_filter.items():
                    if data.get(field, None) != value:
                        exclude_record = True

                if exclude_record:
                    continue

                # Append with shard id for sorting
                all_records.append(
                    {
                        "shard_id": shard,
                        "timestamp": record["ApproximateArrivalTimestamp"].astimezone(
                            pytz.UTC
                        ),
                        "data": data,
                    }
                )
                record_count += 1

    # Sort records by timestamp
    sorted_records = sorted(all_records, key=itemgetter("timestamp"))

    return sorted_records


def _get_print_kwargs(output_file):
    return {"file": open(output_file, "w")} if output_file else {}


def print_data(records, data_type, output_file):
    dict_data = []
    serializer = ProtoSerializer()
    for record in records:
        proto_event_str_encoded = record["data"].get("payload", None)
        proto_event_str = b64decode(proto_event_str_encoded)
        meta = MessageToDict(serializer.deserialize_meta(proto_event_str))
        decoded_data = MessageToDict(serializer.deserialize(proto_event_str))
        tracks_count = len(decoded_data["tracks"]) if "tracks" in decoded_data else None

        device_id = record["data"].get("device_id", "")
        measurement_id = record["data"].get("measurement_id", "")
        shard_id = record.get("shard_id", "")

        default_out = {
            "ApproximateArrivalTimestamp": record["timestamp"].isoformat(),
            "device_id": device_id,
            "measurement_id": measurement_id,
            "shard_id": shard_id,
            "tracks_count": tracks_count,
        }

        if data_type == "ALL":
            dict_data.append(
                {
                    **default_out,
                    "payload": proto_event_str_encoded,
                    "streamed_record": record,
                    "payload_meta": meta,
                    "event_data": decoded_data,
                }
            )
        elif data_type == "META":
            dict_data.append(
                {
                    **default_out,
                    "meta": meta,
                }
            )
        elif data_type == "TRACKS":
            dict_data.append(
                {
                    **default_out,
                    "event_data": decoded_data,
                }
            )
        elif data_type == "RAW_PAYLOADS":
            # As sent by ARGOS devices (only base64encoded)
            dict_data.append(
                {
                    **default_out,
                    "payload": proto_event_str_encoded,
                    "meta": meta,
                }
            )
        elif data_type == "STREAMED_RECORDS":
            # As received to Kinesis
            dict_data.append(
                {
                    **default_out,
                    "streamed_record": record["data"],
                }
            )

    print(
        json.dumps(dict_data, indent=3, cls=DateTimeEncoder),
        **_get_print_kwargs(output_file),
    )


def print_raw_data(records, output_file=None):
    header = ["# ", "Shard Id", "Timestamp", "Device Id", "Measurement Id", "Payload"]
    table_data = []

    for record in records:
        payload = record["data"].get("payload", str(record["data"].get("data", "")))
        device_id = record["data"].get("device_id", "")
        measurement_id = record["data"].get("measurement_id", "")
        # Truncate payload if necessary
        truncated_payload = payload[:25] + ("..." if len(payload) > 25 else "")
        table_data.append(
            [
                record["shard_id"],
                record["timestamp"].isoformat(),
                device_id,
                measurement_id,
                truncated_payload,
            ]
        )

    print_table_data(header, table_data, output_file)


def print_table_data(header, table_data, output_file=None):
    try:
        from tabulate import tabulate

        print(
            tabulate(
                (
                    itertools.chain(
                        [str(index).zfill(len(str(len(table_data))))], elements
                    )
                    for index, elements in enumerate(table_data, start=1)
                ),
                headers=header,
                tablefmt="simple",
            )
        )
    except ModuleNotFoundError:
        print("\t".join(header), **_get_print_kwargs(output_file))
        for i, row in enumerate(table_data):
            print(
                "\t".join([str(i)] + [str(e) for e in row]),
                **_get_print_kwargs(output_file),
            )


def main():
    parser = argparse.ArgumentParser(description="Get records from a Kinesis stream.")
    parser.add_argument("stream_name", type=str, help="The name of the Kinesis stream.")
    parser.add_argument(
        "from_timestamp",
        type=str,
        help="The timestamp from which to start reading records (ISO 8601 format).",
    )
    parser.add_argument(
        "--max-records",
        type=int,
        default=100,
        help="The maximum number of records to return for each shard. Defaults to 100.",
    )
    parser.add_argument(
        "--max-retry",
        type=int,
        default=1,
        help=(
            "The maximum number of times to traverse through the stream if no record is"
            " found."
        ),
    )
    parser.add_argument(
        "--shard-id",
        type=str,
        help="A specific shard ID. If not provided, all shards are queried.",
    )
    parser.add_argument(
        "--data-type",
        type=str,
        choices=["RAW", "META", "TRACKS", "RAW_PAYLOADS", "STREAMED_RECORDS", "ALL"],
        default="TRACKS",
        help=(
            "The type of data to output: "
            "RAW (raw data as table), "
            "META (meta data as JSON), "
            "TRACKS (track data as JSON). "
            "Default is TRACKS."
        ),
    )
    parser.add_argument(
        "--measurement-id",
        type=str,
        required=False,
        help="Filter the data by the specified measurement ID.",
    )
    parser.add_argument(
        "--device-id",
        type=str,
        required=False,
        help="Filter the data by the specified device ID.",
    )
    parser.add_argument(
        "--output-file",
        type=str,
        required=False,
        help="Output data to this file.",
    )

    args = parser.parse_args()

    data_filter = {}
    if args.measurement_id:
        data_filter["measurement_id"] = args.measurement_id
    if args.device_id:
        data_filter["device_id"] = args.device_id

    records = get_records(
        stream_name=args.stream_name,
        from_timestamp=args.from_timestamp,
        max_records=args.max_records,
        shard_id=args.shard_id,
        max_retry_on_empty_records=args.max_retry,
        data_filter=data_filter,
    )

    if not records:
        print("No records found")
        return 0

    if args.data_type == "RAW":
        print_raw_data(records, args.output_file)
    else:
        print_data(records, args.data_type, args.output_file)

    return 0


if __name__ == "__main__":
    sys.exit(main())
