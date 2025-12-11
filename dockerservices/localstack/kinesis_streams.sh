#!/usr/bin/env bash

set -x

available_kinesis_streams=$(awslocal kinesis list-streams)
if [[ "${available_kinesis_streams}" != *"${AP_KINESIS_OUTPUT_STREAM_NAME}"* ]]; then
  awslocal kinesis create-stream --stream-name ${AP_KINESIS_OUTPUT_STREAM_NAME} \
  --shard-count=4 \
  --stream-mode-details StreamMode=ON_DEMAND
fi

set +x
