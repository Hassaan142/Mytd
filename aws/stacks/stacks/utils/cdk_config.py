import os.path

import boto3
import dataclasses
from pathlib import Path

STACKS_DIR = Path(__file__).resolve().parent.parent
BASE_DIR = str(STACKS_DIR.parent)

env = os.environ.get
_ALLOWED_ENVIRONMENTS = {"test", "prod", "dev"}
_ENV_VARIABLE_NAME = "TARGET_ENVIRONMENT"
_TARGET_ENV = env(_ENV_VARIABLE_NAME, None)

_AWS_PROFILE_VARIABLE_NAME = "AWS_PROFILE"
_AWS_PROFILE = env(_AWS_PROFILE_VARIABLE_NAME, None)


_MUST_DEFINE_ENV_VARIABLES = [_ENV_VARIABLE_NAME]
if not env("AWS_NO_PROFILE", 0):
    _MUST_DEFINE_ENV_VARIABLES.append(_AWS_PROFILE_VARIABLE_NAME)

for env_variable in _MUST_DEFINE_ENV_VARIABLES:
    if env_variable not in os.environ:
        raise EnvironmentError(
            f"Environment variable '{env_variable}' not found. "
            f"This is a security measure to ensure that stack is not deployed to an unintended environment"
        )

if _TARGET_ENV not in _ALLOWED_ENVIRONMENTS:
    raise EnvironmentError(
        f"Invalid value for environment variable '{_ENV_VARIABLE_NAME}'. "
        f"Expected one of {_ALLOWED_ENVIRONMENTS}, but got '{_TARGET_ENV}'."
    )

_TARGET_ENV_FULL_NAME = {
    "dev": "development",
    "test": "testing",
    "prod": "production",
}[_TARGET_ENV]


@dataclasses.dataclass
class EnvironmentConfig:
    target_env: str
    target_env_full_name: str
    aws_profile: str


@dataclasses.dataclass
class AwsAccountConfig:
    account_id: str
    region: str


aws_account_config = AwsAccountConfig(
    account_id=boto3.Session(profile_name=env("AWS_PROFILE"))
    .client("sts")
    .get_caller_identity()
    .get("Account"),
    region=env("AWS_REGION_NAME") or boto3.Session().region_name,
)
env_config = EnvironmentConfig(
    target_env=_TARGET_ENV,
    target_env_full_name=_TARGET_ENV_FULL_NAME,
    aws_profile=_AWS_PROFILE,
)


def evaluate_bool_env(value, default=False):
    if value is None:
        return default
    if value.isdigit():
        return bool(int(value))
    return value.lower() == "true"


def get_env_aware_string(string: str, empty_if_prod=False):
    if empty_if_prod and env_config.target_env == "prod":
        return ""

    return string.format(env=env_config.target_env)


# mytrafficdata2.com is the main
# mytd2.com is just for test
domain_base = "mytrafficdata2.com"
site_base_url = "{}{}".format(
    get_env_aware_string("{env}.", empty_if_prod=True), domain_base
)
