//@flow
import React, { Fragment, useEffect, useState } from 'react';
import type { FailedMeasurementUploadData, TaskArtifact, TaskStatus } from '../../typedefs';
import { Button, Container, Header, Icon, Modal } from 'semantic-ui-react';
import { T, useTranslators } from 'lib/lioness';
import * as actionCreators from '../../actionCreators';
import { Link } from 'react-router-dom';
import LoadingSpinner from 'modules/app/components/LoadingSpinner';
import {
  artifactsAreInteresting,
  getMeasurementUploadFailedId,
} from '../MeasurementUploadFailedUtils';
import { useGlobalAction } from 'lib/comms_v2/nonGetActions';
import { useToasts } from 'react-toast-notifications';
import { useCrudResponseToasts } from 'modules/app/hooks/crud';

type Props = {
  taskStatus: TaskStatus,
  open: boolean,
  onClose: boolean => void,
  mutateUserTasks: () => void,
};
const TaskArtifactModal = (props: Props) => {
  const { taskStatus, open, onClose, mutateUserTasks } = props;
  const { t } = useTranslators();
  const artifacts: TaskArtifact[] = taskStatus?.artifacts && taskStatus.artifacts;
  const addToast = useToasts().addToast;
  const [addCrudSuccessToast, addCrudErrorToast] = useCrudResponseToasts(addToast);

  // TODO: -Hassan: We may need to plan a more robust system when we got more type of errors to report
  //    Have some ideas but we can implement those once we have more error types to work with
  // Assuming that this will only be placed in the final artifact
  const [failedMeasurementUploadId, setFailedMeasurementUploadId] = useState(undefined);
  const [
    failedMeasurementUploadData: FailedMeasurementUploadData,
    setFailedMeasurementUploadData,
  ] = useState(undefined);
  const getFailedMeasurementUploadData = useGlobalAction(
    actionCreators.getFailedMeasurementUploadData
  );
  const resolveFailedMeasurementUploadData = useGlobalAction(
    actionCreators.resolveFailedMeasurementUploadData
  );

  !failedMeasurementUploadId &&
    taskStatus &&
    artifactsAreInteresting(taskStatus.artifacts, taskStatus.taskClass, taskStatus.state) &&
    setFailedMeasurementUploadId(
      getMeasurementUploadFailedId(taskStatus.artifacts[taskStatus.artifacts.length - 1])
    );

  useEffect(() => {
    setFailedMeasurementUploadId(undefined);
    setFailedMeasurementUploadData(undefined);
  }, [taskStatus]);

  useEffect(() => {
    failedMeasurementUploadId &&
      !failedMeasurementUploadData &&
      getFailedMeasurementUploadData(failedMeasurementUploadId)
        .then(data => setFailedMeasurementUploadData(data))
        .catch(error => addCrudErrorToast(error, t('Failed Measurement Upload object not found')));
    // eslint-disable-next-line 
    // react-hooks/exhaustive-deps
  }, [failedMeasurementUploadId]);

  const hasFailedMeasurementUploadData = (artifact: TaskArtifact) => {
    return (
      failedMeasurementUploadId &&
      taskStatus &&
      artifactsAreInteresting([artifact], taskStatus.taskClass, taskStatus.state)
    );
  };

  const onResolve = () => {
    resolveFailedMeasurementUploadData(failedMeasurementUploadId)
      .then(() => {
        addCrudSuccessToast('Issue Resolved');
        mutateUserTasks();
      })
      .catch(error => addCrudErrorToast(error, 'Problem Resolving Issue'))
      .finally(() => onClose());
  };

  return (
    <Modal open={open} onClose={onClose}>
      <Header>
        <Icon name="alarm" />
        <Header.Content>
          <T>{`Task Output: ${taskStatus?.name}` || 'Loading'}</T>
        </Header.Content>
      </Header>
      <Modal.Content>
        <Container
          style={{
            borderRadius: '4.5px',
            minHeight: '15vh',
            maxHeight: '50vh',
            overflow: 'auto',
            background: 'lightgray',
            padding: 15,
          }}
        >
          {!artifacts?.length ? (
            <p>Nothing Here...</p>
          ) : (
            artifacts?.map(artifact => {
              return (
                <Fragment key={artifact.created}>
                  <span style={{ display: 'flex' }}>
                    <p style={{ fontWeight: 1000 }}>
                      <T>{`[${artifact.name}]:`}</T>
                    </p>
                    <p style={{ marginLeft: 8 }}>
                      <T>{artifact.text}</T>
                    </p>
                  </span>

                  {hasFailedMeasurementUploadData(artifact) &&
                    (failedMeasurementUploadData?.files ? (
                      failedMeasurementUploadData.files.map(file => (
                        <Link
                          key={file.id}
                          to={{ pathname: file.file }}
                          target={'_blank'}
                          style={{
                            marginLeft: 8,
                          }}
                        >
                          {file.file}
                        </Link>
                      ))
                    ) : (
                      <LoadingSpinner />
                    ))}
                </Fragment>
              );
            })
          )}
        </Container>
      </Modal.Content>
      <Modal.Actions>
        {failedMeasurementUploadData && (
          <Button color={'blue'} onClick={onResolve}>
            <T>Resolve</T>
          </Button>
        )}

        <Button color="green" onClick={onClose} inverted>
          <T>Close</T>
        </Button>
      </Modal.Actions>{' '}
    </Modal>
  );
};

export default TaskArtifactModal;
