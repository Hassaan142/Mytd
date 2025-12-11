//@flow
import React, { useEffect, useState } from 'react';
import { Progress, Table } from 'semantic-ui-react';
import { USER_TASK_STATES } from 'lib/constants';
import { useTranslators } from 'lib/lioness';
import useTaskPollingHandler from 'modules/app/hooks/useTaskPollingHandler';
import { Icon } from 'semantic-ui-react';
import { cancelUserTask } from '../../actionCreators';
import { useGlobalAction } from 'lib/comms_v2/nonGetActions';
import { useToasts } from 'react-toast-notifications';
import { useCrudResponseToasts } from '../../../app/hooks/crud';
import { formatDateReadable } from 'i18n/util';
import type { TaskArtifact } from '../../typedefs';
import { artifactsAreInteresting } from '../MeasurementUploadFailedUtils';

type Props = {
  taskId: string,
  name: string,
  state: string,
  organizationName: string,
  taskClass: string,
  initialTaskProgress: number,
  createdAtDate: Date,
  mutateUserTasks: () => {},
  taskPollingInterval: number,
  onTaskSucceeded: () => void,
  onTaskCanceled: () => void,
  tokenDecoded: *,
  activateArtifactsViewer: () => void,
  artifacts: TaskArtifact[],
  tz?: string,
};

const getTaskName = (rawName: string, t: Function) => {
  try {
    const taskInfo = JSON.parse(rawName);
    switch (taskInfo.type) {
      default:
      case 'import':
        return `${t('Import')} ${taskInfo.names[0]}`;
      case 'import-merge':
        return `${t('Merge')} ${taskInfo.names[0]} and ${taskInfo.names[1]}`;
      case 'split':
        return `${t('Split')} ${taskInfo.names[0]}`;
      case 'split-merge':
        return `${t('Split')} ${taskInfo.names[0]} and ${taskInfo.names[1]}`;
    }
  } catch (e) {
    // Backwards compatibility for names which were just strings, no JSON
    return rawName;
  }
};

const TasksTableRow = (props: Props) => {
  const {
    taskId,
    name: rawName,
    state,
    organizationName,
    taskClass,
    initialTaskProgress,
    createdAtDate,
    mutateUserTasks,
    taskPollingInterval,
    onTaskSucceeded,
    onTaskCanceled,
    tokenDecoded,
    artifacts,
    activateArtifactsViewer,
    tz,
  } = props;
  const addToast = useToasts().addToast;
  const [addCrudSuccessToast, addCrudErrorToast] = useCrudResponseToasts(addToast);
  const { t, locale } = useTranslators();
  const taskName = getTaskName(rawName, t);

  const [taskPollingState, setTaskPollingState] = useState(false);
  const [taskState, setTaskState] = useState(state);
  const { startPollingTask, getTaskProgress } = useTaskPollingHandler(
    Math.min(taskPollingInterval, 3000)
  );
  const cancelTask = useGlobalAction(cancelUserTask);
  setTimeout(
    () => {
      if (state === USER_TASK_STATES.in_progress && !taskPollingState) {
        setTaskPollingState(true);
        startPollingTask(taskId)
          .then(() => setTaskState(USER_TASK_STATES.succeeded))
          .catch(() => setTaskState(USER_TASK_STATES.failed));
      }
    },
    Math.floor(Math.random() * taskPollingInterval)
  );

  // TODO: -Hassan: This approach reloads the whole component (TaskListScreen) which seems unnecessary.
  //  We should just seamlessly update the filter counts (for example when an in-progress task moves
  //  to succeeded or failed state) and refilter the results.
  useEffect(() => {
    if (
      taskPollingState &&
      (taskState === USER_TASK_STATES.succeeded || taskState === USER_TASK_STATES.failed)
    ) {
      onTaskSucceeded();
      mutateUserTasks();
    }
  }, [mutateUserTasks, taskPollingState, taskState, onTaskSucceeded]);

  const onCancelTaskClicked = () => {
    cancelTask(taskId, taskName)
      .then(() => {
        addCrudSuccessToast('Task was cancelled');
        onTaskCanceled();
        mutateUserTasks();
      })
      .catch((error) => addCrudErrorToast(error));
  };

  const canCancelTask = () =>
    [USER_TASK_STATES.in_progress, USER_TASK_STATES.pending, USER_TASK_STATES.retrying].includes(
      taskState
    );

  return (
    <>
      <Table.Cell>{`${taskId.substring(0, 10)}...`}</Table.Cell>
      <Table.Cell>{taskName}</Table.Cell>
      <Table.Cell>{formatDateReadable(createdAtDate, locale, true, tz)}</Table.Cell>
      {tokenDecoded.isSuperuser && <Table.Cell>{organizationName}</Table.Cell>}
      <Table.Cell>{t(taskState)}</Table.Cell>
      <Table.Cell>
        <Progress
          percent={
            taskState === USER_TASK_STATES.in_progress
              ? getTaskProgress() || initialTaskProgress
              : taskState === USER_TASK_STATES.succeeded
                ? 100
                : initialTaskProgress
          }
          size={'small'}
          progress
          color={
            taskState === USER_TASK_STATES.in_progress
              ? 'blue'
              : taskState === USER_TASK_STATES.failed
                ? 'red'
                : taskState === USER_TASK_STATES.canceled
                  ? 'red'
                  : 'green'
          }
        />
      </Table.Cell>
      <Table.Cell textAlign={'center'}>
        <Icon
          onClick={onCancelTaskClicked}
          name={'close'}
          disabled={!canCancelTask()}
          color={canCancelTask() ? 'red' : 'grey'}
        />
        {artifactsAreInteresting(artifacts, taskClass, taskState) && (
          <Icon onClick={activateArtifactsViewer} name={'exclamation circle'} />
        )}
      </Table.Cell>
    </>
  );
};

export default TasksTableRow;
