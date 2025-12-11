//@flow
import type { TaskArtifact } from '../typedefs';

export const textIsJsonParsable = (artifact: TaskArtifact) => {
  try {
    JSON.parse(artifact.text);
    return true;
  } catch (e) {
    return false;
  }
};

export const getMeasurementUploadFailedId = (artifact: TaskArtifact) =>
  JSON.parse(artifact.text)['failed_measurement_upload_id'];

export const artifactsAreInteresting = (
  artifacts: TaskArtifact[],
  taskClass: string,
  state: string
) => {
  try {
    return (
      taskClass === 'create_measurement_from_upload' &&
      state === 'Failed' &&
      artifacts?.length > 0 &&
      textIsJsonParsable(artifacts[artifacts.length - 1]) &&
      !!getMeasurementUploadFailedId(artifacts[artifacts.length - 1])
    );
  } catch (e) {
    return false;
  }
};
