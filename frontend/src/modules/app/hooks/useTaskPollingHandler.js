//@flow
import { useCallback, useEffect, useState } from 'react';
import { apiClient } from 'store';
import type { TaskStatus } from '../../tasks/typedefs';

export type TaskPollingState = {
  taskId: number,
  pollingIntervalTimerId: number,
  taskStatus: TaskStatus,
  onTaskSuccess: Function,
  onTaskFailed: Function,
  apiClientErrorCounter: number,
};

const initialState: TaskPollingState = {
  taskId: undefined,
  pollingIntervalTimerId: undefined,
  taskStatus: undefined,
  onTaskSuccess: undefined,
  onTaskFailed: undefined,
  apiClientErrorCounter: 0,
};

const getErrorFromTaskStatus = (taskStatus: TaskStatus) => {
  if (taskStatus.state === 'Failed') {
    try {
      return JSON.parse(taskStatus.artifacts[0].text);
    } catch (e) {
      return { code: 'unknown' };
    }
  } else if (taskStatus.state === 'Canceled') {
    return { code: 'canceled' };
  }
};

const useTaskPollingHandler = (pollingInterval: number = 2500) => {
  const [state, setState] = useState(initialState);
  const onTaskFailed = state.onTaskFailed;
  const onTaskSuccess = state.onTaskSuccess;

  const startPollingTask = useCallback(
    (taskId: number) =>
      new Promise((resolve, reject) => {
        if (state.taskId) throw new Error('Polling has already been started for this handler.');
        setState({ type: 'start', taskId, onTaskSuccess: resolve, onTaskFailed: reject });
      }),
    [state.taskId]
  );

  const getTaskProgress = useCallback(
    () =>
      state.taskStatus
        ? Math.round((state.taskStatus.completedSteps / state.taskStatus.totalSteps) * 100)
        : 0,
    [state.taskStatus]
  );

  useEffect(() => {
    if (!state.taskId) return;
    let apiClient404ErrorCounter = 0;
    const abortController = new AbortController();
    const timer = setInterval(async () => {
      await apiClient
        .get(`/tasks/${state.taskId}/`, { signal: abortController.signal })
        .then(response => {
          setState(s => ({ ...s, taskStatus: response }));
          apiClient404ErrorCounter = 0;
        })
        .catch(error => {
          // Consider task ramp up time
          if (
            (error.response && error.response.status !== 404) ||
            apiClient404ErrorCounter++ === Math.floor(90000 / pollingInterval)
          ) {
            clearInterval(timer);
            setState(initialState);
            onTaskFailed({ code: 'unknown_error' });
          }
        });
    }, pollingInterval);
    setState(s => ({ ...s, pollingIntervalTimerId: timer }));
    return () => {
      clearInterval(timer);
      abortController.abort();
    };
  }, [setState, pollingInterval, state.taskId, onTaskFailed, state.apiClientErrorCounter]);

  useEffect(() => {
    if (state.taskStatus && state.pollingIntervalTimerId) {
      if (state.taskStatus.state === 'Succeeded') {
        clearInterval(state.pollingIntervalTimerId);
        onTaskSuccess(state.taskStatus.artifacts);
        setState(initialState);
      }
      if (state.taskStatus.state === 'Failed' || state.taskStatus.state === 'Canceled') {
        clearInterval(state.pollingIntervalTimerId);
        onTaskFailed(getErrorFromTaskStatus(state.taskStatus));
        setState(initialState);
      }
    }
  }, [state.taskStatus, state.pollingIntervalTimerId, onTaskSuccess, onTaskFailed]);

  return {
    startPollingTask,
    getTaskProgress,
    isTaskRunning:
      state.taskStatus &&
      (state.taskStatus.state === 'Pending' ||
        state.taskStatus.state === 'Retrying' ||
        state.taskStatus.state === 'In Progress'),
  };
};

export default useTaskPollingHandler;
