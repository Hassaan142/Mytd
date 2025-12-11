#!/usr/bin/env bash

set -x

available_queues=$(awslocal sqs list-queues)
if [[ "${available_queues}" != *"${AP_SQS_RAW_EVENTS_QUEUE_NAME}"* ]]; then
  awslocal sqs create-queue --queue-name ${AP_SQS_RAW_EVENTS_QUEUE_NAME} \
    --attributes file:///tmp/sqs_ap_raw_messages_queue_attributes.json
fi

set +x
