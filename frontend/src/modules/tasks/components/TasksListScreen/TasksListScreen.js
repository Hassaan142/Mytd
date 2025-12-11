//@flow
import React, { useCallback, useState } from 'react';
import { T, useTranslators } from 'lib/lioness';
import { Header, Label, Segment } from 'semantic-ui-react';
import * as actionCreators from 'modules/tasks/actionCreators';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';
import TasksList from '../TasksTable';
import { USER_TASK_STATES } from 'lib/constants';
import { useDecodedJwtToken } from 'modules/app/components/Root';

const TasksListScreen = () => {
  const tokenDecoded = useDecodedJwtToken();
  const userTasksCollectionEntity = useGlobalSWR(actionCreators.getUserTasks());
  const [activeFilter, setActiveFilter] = useState(USER_TASK_STATES.in_progress);
  const { t } = useTranslators();

  const getFilterLabel = (name: string, text: string, amount: number) => {
    return activeFilter === name ? (
      <Label color={'blue'} onClick={() => onFilterClicked(name)} style={{ cursor: 'pointer' }}>
        {t(text)}
        &nbsp; &nbsp;
        {amount}
      </Label>
    ) : (
      <Label onClick={() => onFilterClicked(name)} style={{ cursor: 'pointer' }}>
        {t(text)}
        &nbsp; &nbsp;
        {amount}
      </Label>
    );
  };
  const onFilterClicked = (name) => {
    if (name !== activeFilter) setActiveFilter(name);
  };

  const nInProgressTasks = userTasksCollectionEntity.data
    ? userTasksCollectionEntity.data.filter((o) => o.state === USER_TASK_STATES.in_progress).length
    : 0;
  const nSucceededTasks = userTasksCollectionEntity.data
    ? userTasksCollectionEntity.data.filter((o) => o.state === USER_TASK_STATES.succeeded).length
    : 0;
  const nFailedTasks = userTasksCollectionEntity.data
    ? userTasksCollectionEntity.data.filter((o) => o.state === USER_TASK_STATES.failed).length
    : 0;
  const nPendingTasks = userTasksCollectionEntity.data
    ? userTasksCollectionEntity.data.filter((o) => o.state === USER_TASK_STATES.pending).length
    : 0;
  const nRetryingTasks = userTasksCollectionEntity.data
    ? userTasksCollectionEntity.data.filter((o) => o.state === USER_TASK_STATES.retrying).length
    : 0;
  const nCanceledTasks = userTasksCollectionEntity.data
    ? userTasksCollectionEntity.data.filter((o) => o.state === USER_TASK_STATES.canceled).length
    : 0;

  const onTaskSucceeded = useCallback(() => {
    nInProgressTasks === 1 && setActiveFilter(USER_TASK_STATES.succeeded);
  }, [nInProgressTasks]);

  const onTaskCanceled = useCallback(() => {
    nInProgressTasks === 1 && setActiveFilter(USER_TASK_STATES.canceled);
  }, [nInProgressTasks]);

  return (
    <Segment basic>
      <Header>
        <T>Tasks</T>
      </Header>
      <Segment.Inline>
        {/*{getFilterLabel(*/}
        {/*  'all',*/}
        {/*  `All`,*/}
        {/*  userTasksCollectionEntity.data && userTasksCollectionEntity.data.length*/}
        {/*)}*/}
        {getFilterLabel(USER_TASK_STATES.in_progress, `In Progress`, nInProgressTasks)}
        {getFilterLabel(USER_TASK_STATES.succeeded, `Succeeded`, nSucceededTasks)}
        {getFilterLabel(USER_TASK_STATES.failed, `Failed`, nFailedTasks)}
        {getFilterLabel(USER_TASK_STATES.canceled, `Canceled`, nCanceledTasks)}
        {getFilterLabel(USER_TASK_STATES.retrying, `Retrying`, nRetryingTasks)}
        {getFilterLabel(USER_TASK_STATES.pending, `Pending`, nPendingTasks)}
      </Segment.Inline>
      <LoadingOrErrorWrapper swrEntity={userTasksCollectionEntity}>
        <TasksList
          userTasks={userTasksCollectionEntity.data}
          mutateUserTasks={userTasksCollectionEntity.mutate}
          activeFilter={activeFilter}
          onTaskSucceeded={onTaskSucceeded}
          onTaskCanceled={onTaskCanceled}
          tokenDecoded={tokenDecoded}
        />
      </LoadingOrErrorWrapper>
    </Segment>
  );
};

export default TasksListScreen;
