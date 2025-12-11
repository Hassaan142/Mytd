//@flow
import type { CrudAction } from 'lib/comms_v2/typeDefs';
import { createRecord, fetchCollection, fetchRecord } from 'lib/comms_v2/actionCreators';

export const getUserTasks = (): CrudAction => {
  return fetchCollection('user-task', `/tasks/`);
};

export const getUserTaskStats = (): CrudAction => {
  return fetchCollection('user-task', `/tasks/stats/`);
};

export const getUserTask = (taskId): CrudAction => {
  return fetchRecord('user-task', taskId, `/tasks/`);
};

export const cancelUserTask = (taskId): CrudAction => {
  return createRecord('user-task', `/tasks/${taskId}/cancel/`);
};

export const getFailedMeasurementUploadData = failedMeasurementUploadID => {
  return fetchRecord(
    'FailedMeasurementUpload',
    failedMeasurementUploadID,
    `/measuring/failed-measurement-uploads/${failedMeasurementUploadID}/`
  );
};

export const resolveFailedMeasurementUploadData = failedMeasurementUploadID => {
  return fetchRecord(
    'FailedMeasurementUpload',
    failedMeasurementUploadID,
    `/measuring/failed-measurement-uploads/${failedMeasurementUploadID}/resolve`
  );
};
