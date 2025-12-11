DEFAULT_STACK_NAME = "ArgosPermanentStack"

DEFAULT_KINESIS_INPUT_STREAM_NAME = "ArgosPermanentRawMessages"
DEFAULT_KINESIS_OUTPUT_STREAM_NAME = "ArgosPermanentPassages"

DEFAULT_SQS_RAW_EVENTS_QUEUE_NAME = "ArgosPermanentRawMessagesQueue.fifo"

DEFAULT_IOT_CORE_THING_GROUP_NAME = "ARGOS_Permanent"
DEFAULT_IOT_CORE_THING_TYPE_NAME = "ARGOS_Permanent_Type"
DEFAULT_IOT_CORE_TOPIC_RULE_NAME = "ArgosPermanentToKinesisProducer"
DEFAULT_IOT_CORE_TOPIC_URL = "argos/devices/+/up/+/"

DEFAULT_DYNAMODB_COUNTING_STATES_TABLE_NAME = "ArgosPermanentCountingStatesShelf"
DEFAULT_DYNAMODB_SORTING_STATES_TABLE_NAME = "ArgosPermanentSortingStatesShelf"
DEFAULT_DYNAMODB_DISCONTINUOUS_EVENTS_TABLE_NAME = (
    "ArgosPermanentDiscontinuousEventsShelf"
)

DEFAULT_S3_RAW_COUNTING_DATA_BUCKET_NAME = "com.mytrafficdata2.{env}.argos-permanent"

DEFAULT_LAMBDA_SORTING_FUNCTION_NAME = "ArgosPermanentSortingFunction"
DEFAULT_LAMBDA_COUNTING_FUNCTION_NAME = "ArgosPermanentCountingFunction"
