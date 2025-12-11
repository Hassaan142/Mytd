#!/usr/bin/env bash

set -x

available_tables=$(awslocal dynamodb list-tables)
if [[ "${available_tables}" != *"${AP_DYNAMO_DB_COUNTING_STATES_TABLE_NAME}"* ]]; then
  awslocal dynamodb create-table \
           --table-name "${AP_DYNAMO_DB_COUNTING_STATES_TABLE_NAME}" \
           --attribute-definitions AttributeName=measurement_id,AttributeType=S AttributeName=device_id,AttributeType=S \
           --key-schema AttributeName=measurement_id,KeyType=HASH AttributeName=device_id,KeyType=RANGE \
           --billing-mode PAY_PER_REQUEST \
           --table-class STANDARD 
fi
if [[ "${available_tables}" != *"${AP_DYNAMO_DB_SORTING_STATES_TABLE_NAME}"* ]]; then
  awslocal dynamodb create-table \
           --table-name "${AP_DYNAMO_DB_SORTING_STATES_TABLE_NAME}" \
           --attribute-definitions AttributeName=measurement_id,AttributeType=S AttributeName=device_id,AttributeType=S \
           --key-schema AttributeName=measurement_id,KeyType=HASH AttributeName=device_id,KeyType=RANGE \
           --billing-mode PAY_PER_REQUEST \
           --table-class STANDARD
fi
if [[ "${available_tables}" != *"${AP_DYNAMO_DB_DISCONTINUOUS_EVENTS_TABLE_NAME}"* ]]; then
  awslocal dynamodb create-table \
             --table-name "${AP_DYNAMO_DB_DISCONTINUOUS_EVENTS_TABLE_NAME}" \
             --attribute-definitions AttributeName=measurement_id,AttributeType=S \
                AttributeName=event_hash,AttributeType=S \
             --key-schema AttributeName=measurement_id,KeyType=HASH AttributeName=event_hash,KeyType=RANGE \
             --billing-mode PAY_PER_REQUEST \
             --table-class STANDARD
fi

set +x
