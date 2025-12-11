# -*- coding: utf-8 -*-
from __future__ import annotations

from celery.schedules import crontab

from mytd2.settings_base import *

CELERY_BEAT_SCHEDULE = {
    "clean_tusd_files": {
        "task": "measuring.tasks.clean_tusd_files",
        "schedule": crontab(minute=0, hour=2),
    },
    "purge_old_user_tasks": {
        "task": "user_tasks.tasks.purge_old_user_tasks",
        "schedule": crontab(minute=30, hour=2),
    },
    "update_argos_releases": {
        "task": "system.tasks.update_argos_releases",
        "schedule": crontab(hour="6, 18")
    },
    "delete_expired_files": {
        "task": "measuring.tasks.delete_expired_files",
        "schedule": crontab(minute="0", hour="0"),
    }
}
