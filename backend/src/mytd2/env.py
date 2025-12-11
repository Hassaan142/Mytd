import os
from dotenv import load_dotenv
from pathlib import Path


ALLOWED_ENVIRONMENTS = {"testing", "production", "development", "local-dev"}


def load_environment():
    app_env = os.environ.get("ENVIRONMENT", "local-dev")
    if app_env is None:
        raise RuntimeError(f"Environment variable 'ENVIRONMENT' not found.")
    if app_env not in ALLOWED_ENVIRONMENTS:
        raise RuntimeError(
            f"Invalid value for environment variable 'ENVIRONMENT'. "
            f"Expected one of {ALLOWED_ENVIRONMENTS}, but got '{app_env}'."
        )

    # Assuming your .env files are located in the same directory as your settings module
    env_directory = Path(__file__).resolve().parent.parent
    file_names = [".env", f".env.{app_env}", ".env.local", f".env.{app_env}.local"]

    for file_name in file_names:
        file_path = env_directory / file_name
        if os.path.exists(file_path):
            load_dotenv(dotenv_path=file_path)

    return app_env


def get_bool_env(key, default=None):
    value = os.environ.get(key, None)
    if value is None:
        return default
    if value.isdigit():
        return bool(int(value))
    return value.lower() == "true"


def get_env_key(env):
    return {
        "testing": "test",
        "production": "prod",
        "development": "dev",
        "local-dev": "local-dev",
    }.get(env)


SENSITIVE_VARIABLES = [
    "TELTONIKA_RMS_PAT",
    "wifi_password",
    "default_gui_admin_password",
    "system_user_password",
    "server_private_key"
]