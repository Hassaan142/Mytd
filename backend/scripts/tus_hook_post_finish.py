#!/usr/bin/env python3

import argparse
import typing
from typing import Iterable

import inflection
import requests
import json
import os

import six


def convert_camel_case_string_to_snake_case(
    key: str, expand_periods=False, persist_leading_hyphen=False
):
    """
    Convert a CamelCase key to snake case key. For filtering and sorting, can be used to convert camelCased
    model variables as well.

    :param key: string key
    :param expand_periods: convert periods (.) to double underscores (__) to be able to process relations
    (For filtering and sorting by relations)
    :param persist_leading_hyphen: Don't convert the leading hyphen to underscore (For sorting in reverse)
    """
    if expand_periods:
        key = key.replace(".", "__")

    needs_leading_hyphen = persist_leading_hyphen and key[0] == "-"
    if needs_leading_hyphen:
        key = key[1:]

    updated_key = inflection.underscore(key)
    if needs_leading_hyphen:
        updated_key = f"-{updated_key}"
    return updated_key


def camel_to_snake(data: typing.Any, expand_periods=False):
    if isinstance(data, dict):
        return {
            (
                convert_camel_case_string_to_snake_case(
                    key=k, expand_periods=expand_periods
                )
                if isinstance(k, six.string_types)
                else k
            ): camel_to_snake(v)
            for k, v in data.items()
        }
    if isinstance(data, Iterable) and not isinstance(data, six.string_types):
        return [camel_to_snake(item) for item in data]
    return data


def upload_argos_measurement_tus_hook_post_finish(serial, data, endpoint_url):
    """
    Function to post data to the tus_hook_url using the requests library.
    :param serial: The serial number to be sent in the request header
    :param data: The data dictionary to be sent in the request body
    :param endpoint_url: The real URL to send the POST request to
    """
    tus_hook_url = "/tus/"
    full_url = f"{endpoint_url}{tus_hook_url}"

    # Create a copy of the data and add the http_request key
    data_copy = dict(data)
    data_copy["http_request"] = {
        "header": {
            "device_serial": [serial],
        },
    }

    # Set the custom header for the POST request
    headers = {"Content-Type": "application/json", "Hook-Name": "post-finish"}

    # Perform the POST request
    response = requests.post(
        full_url, data=json.dumps(data_copy), headers=headers
    )

    # Check for successful response
    if response.status_code == 200:
        print(f"POST request successful. Response: {response.json()}")
    else:
        print(
            f"POST request failed. Status Code: {response.status_code}, Response: {response.text}"
        )


def main():
    parser = argparse.ArgumentParser(
        description="Send POST request to tus_hook_url using the provided data and serial."
    )
    parser.add_argument("serial", type=str, help="The device serial number")
    parser.add_argument(
        "data_file",
        type=str,
        help="The path to the JSON data file to be sent in the request body",
    )
    parser.add_argument(
        "endpoint_url", type=str, help="The endpoint URL to send the request to"
    )

    args = parser.parse_args()

    # Ensure the data file exists
    if not os.path.isfile(args.data_file):
        print(f"Error: The file {args.data_file} does not exist.")
        return

    # Read the JSON data from the file
    try:
        with open(args.data_file, "r") as file:
            data = json.load(file)
    except json.JSONDecodeError:
        print("Error: The file contains invalid JSON.")
        return
    except Exception as e:
        print(f"Error reading the file: {e}")
        return

    # Call the function to perform the POST request
    upload_argos_measurement_tus_hook_post_finish(
        args.serial, {"upload": camel_to_snake(data)}, args.endpoint_url
    )


if __name__ == "__main__":
    main()
