//@flow

export type TaskArtifact = {
  name: string,
  created: string,
  modified: string,
  file: string,
  text: string,
  url: string,
};
export type TaskStatus = {
  taskId: string,
  name: string,
  state: 'In Progress' | 'Succeeded' | 'Failed',
  stateText: string[],
  completedSteps: number,
  totalSteps: number,
  attempts: number,
  created: string,
  modified: string,
  taskClass: string,
  artifacts: TaskArtifact[],
};
export type TaskStatusStats = {
  canceled: number,
  succeeded: number,
  failed: number,
  pending: number,
  retrying: number,
  inProgress: number,
};

export type FailedMeasurementUploadFile = {
  id: number,
  file: string,
  failedUpload: number,
};
export type FailedMeasurementUploadData = {
  id: number,
  files: FailedMeasurementUploadFile[],
  errorCode: string,
  errorText: string,
  taskStatus: number,
  creatorUser: number,
  creatorDevice: number,
  creatorOrganization: number,
};
