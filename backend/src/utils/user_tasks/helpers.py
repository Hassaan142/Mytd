import typing

import uuid
from user_tasks.models import UserTaskStatus


def create_user_task_status(
    task_class,
    user_id: int,
    name: str,
    total_steps: int = 100,
    task_id: typing.Optional[str] = None,
    parent: UserTaskStatus = None,
    is_container: bool = False
) -> UserTaskStatus:
    if task_id is not None:
        try:
            return UserTaskStatus.objects.get(task_id=task_id)
        except UserTaskStatus.DoesNotExist:
            pass
    return UserTaskStatus.objects.create(
        task_class=task_class.__name__,
        user_id=user_id,
        name=name,
        task_id=task_id or str(uuid.uuid4()),
        is_container=is_container,
        parent=parent,
        total_steps=total_steps,
    )
