import time

import typing
from celery import shared_task
from system.utils.argos_releases import read_and_store_argos_versions


@shared_task(bind=True, name='system.tasks.update_argos_releases', max_retries=3)
def update_argos_releases(self):
    read_and_store_argos_versions()


@shared_task
def sleep(duration_in_s: int = 60, msg: typing.Optional[str] = None):
    time.sleep(duration_in_s)
    if msg:
        print(f"READY: {msg}")
