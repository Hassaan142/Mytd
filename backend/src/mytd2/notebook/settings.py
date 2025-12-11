# -*- coding: utf-8 -*-
from __future__ import annotations

from mytd2.settings_base import *

NOTEBOOK_ARGUMENTS = [
    "--ip",
    "0.0.0.0",
    "--port",
    os.environ.get("NOTEBOOK_PORT", "8888"),
    "--no-browser",
    "--NotebookApp.allow_password_change=False",
    f'--NotebookApp.custom_display_url={os.environ.get("NOTEBOOK_CUSTOM_DISPLAY_URL", "")}',
    f'--MappingKernelManager.cull_idle_timeout={os.environ.get("NOTEBOOK_CULL_IDLE_TIMEOUT", 900)}',
    f'--MappingKernelManager.cull_interval={os.environ.get("NOTEBOOK_CULL_IDLE_TIMEOUT", 300)}',
]

if get_bool_env("ALLOW_ROOT", False):
    NOTEBOOK_ARGUMENTS.append("--allow-root")

# Simple password to access notebook easily on local dev
if DEBUG and ENVIRONMENT_KEY == "local-dev":
    # 11
    NOTEBOOK_ARGUMENTS.extend(
        [
            "--NotebookApp.password='argon2:$argon2id$v=19$m=10240,t=10,p=8$jJ57sn8jo5JEmZPG2kCFow$dAmGRVOb80cJShCu43M0oA'",
            "--NotebookApp.iopub_msg_rate_limit=10000",
        ]
    )
else:
    NOTEBOOK_ARGUMENTS.append(
        f'--NotebookApp.shutdown_no_activity_timeout={os.environ.get("NOTEBOOK_SHUTDOWN_NO_ACTIVITY_TIMEOUT", 3600)}'
    )
