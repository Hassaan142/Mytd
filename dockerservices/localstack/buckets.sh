#!/usr/bin/env bash

set -x

available_buckets=$(awslocal s3api list-buckets)
if [[ "${available_buckets}" != *"${AWS_STORAGE_MEDIA_BUCKET_NAME}"* ]]; then
  awslocal s3 mb "s3://${AWS_STORAGE_MEDIA_BUCKET_NAME}"
fi
# Can be defined in AWS Argos Permanent .env.local safely without risk of getting deployed somewhere
if [[ "${available_buckets}" != *"${AP_S3_RAW_COUNTING_DATA_BUCKET_NAME}"* ]]; then
  awslocal s3 mb "s3://${AP_S3_RAW_COUNTING_DATA_BUCKET_NAME}"
fi


set +x
