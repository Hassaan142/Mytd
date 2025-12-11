from __future__ import annotations

from urllib import request

import boto3
import json
import os
import time
import typing
from botocore.exceptions import ClientError
from socket import timeout
from urllib.error import HTTPError, URLError

if typing.TYPE_CHECKING:
    # Won't import at runtime since it is not available
    from mypy_boto3_ec2 import EC2ServiceResource


class SocketTimeoutError(timeout):
    pass


MAX_TRIES = 5
TIMEOUT = 15

_ec2: EC2ServiceResource = boto3.resource(
    "ec2", region_name=os.environ.get("AWS_REGION", "eu-central-1")
)

INSTANCE = _ec2.Instance(os.environ.get("MYTD2_EC2_INSTANCE_ID"))
DOMAIN = os.environ.get("MYTD2_EC2_DOMAIN")


def lambda_handler(event, context):
    current_try = int(event.get("queryStringParameters", {}).get("try", "1"))
    print(f"Current try: {current_try}")
    start_time = time.time()
    instance_running = False
    success = False
    while time.time() < start_time + TIMEOUT:
        try:
            if not instance_running:
                print("Starting instance...")
                INSTANCE.start()
                INSTANCE.wait_until_running()
                print("Instance started.")
                instance_running = True
            print(f"Trying GET on `https://api.{DOMAIN}`")
            request.urlopen(f"https://api.{DOMAIN}", timeout=5).getcode()
        except ClientError as exc:
            print(f"Instance operation error : {str(exc)}")
        except (HTTPError, URLError) as exc:
            print(f"Get request error: {str(exc)}")
            time.sleep(5)
        except SocketTimeoutError:
            print("GET request timed out.")
        else:
            success = True
            break

    if not success and current_try < MAX_TRIES:
        print(f"Will retry ({current_try} / {MAX_TRIES})")
        redirect_location = f"{event['rawPath']}?try={current_try + 1}"
    else:
        redirect_location = f"https://{DOMAIN}"

    return {
        "statusCode": 302,
        "body": json.dumps({}),
        "headers": {"Location": redirect_location},
    }
