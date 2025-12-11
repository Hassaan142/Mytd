#!/usr/bin/env python3

import argparse
import json
import boto3
from typing import Dict


def read_file(file_path: str) -> str:
    with open(file_path, "r") as file:
        return file.read()


def main(cert_path: str, pkey_path: str, secret_name: str):
    # Read the files
    cert_data = read_file(cert_path)
    pkey_data = read_file(pkey_path)

    # Combine the data into a dictionary
    data_dict: Dict[str, str] = {"cert": cert_data, "private_key": pkey_data}

    # Serialize the dictionary to JSON
    json_data = json.dumps(data_dict)

    # Initialize a boto3 client for AWS Secrets Manager
    client = boto3.client("secretsmanager")

    # Store the JSON data in AWS Secrets Manager
    client.put_secret_value(SecretId=secret_name, SecretString=json_data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Store ARGOS HTTP cert and private key in AWS Secrets Manager."
    )
    parser.add_argument(
        "--cert", required=True, help="Path to the certificate (chain) file."
    )
    parser.add_argument("--key", required=True, help="Path to the private key file.")
    parser.add_argument(
        "--secret_name",
        required=True,
        help="Name of the AWS secret to store the data in.",
    )
    args = parser.parse_args()

    main(args.cert, args.key, args.secret_name)
