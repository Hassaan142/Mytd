//@flow
import React, { useCallback, useEffect, useState } from 'react';
import { useDispatch } from 'react-redux';
import { push } from 'connected-react-router';
import { useToasts } from 'react-toast-notifications';
import {
  Button,
  Container,
  Dimmer,
  Divider,
  Loader,
  Message,
  Modal,
  Segment,
  Step,
} from 'semantic-ui-react';
import { T, useTranslators } from 'lib/lioness';
import isEqual from 'lodash/isEqual';
import config from 'config';
import { useCrudResponseToasts } from 'modules/app/hooks/crud';
import * as actionCreators from 'modules/measurements/actionCreators';
import { getFileValidity } from 'modules/measurements/actionCreators';
import SelectMeasuringSiteScreen from 'modules/measurements/components/SelectMeasuringSiteScreen';
import EditPortLinesScreen from 'modules/measurements/components/EditPortLinesScreen';
import UploadScreen from './UploadScreen';
import { Container as SubscreenContainer } from './Styled';
import type {
  FileValidityData,
  Measurement,
  MeasurementTimeline,
} from 'modules/measurements/typedefs';
import { VerifiedFileEnvelopeResponse } from 'modules/measurements/typedefs';
import { useGlobalAction } from 'lib/comms_v2/nonGetActions';
import ImportPlanningScreen from '../ImportPlanningScreen';
import type { TaskArtifact } from 'modules/tasks/typedefs';
import { apiClient } from 'store';

import useTaskPollingHandler from 'modules/app/hooks/useTaskPollingHandler';
import DeleteButton from 'modules/app/components/Button/DeleteButton';
import { ErrorMessage } from 'modules/app/components/StatusMessages';
import CrudBaseErrorMessage from 'modules/app/components/CrudStatusMessages/CrudBaseErrorMessage';
import { Link } from 'react-router-dom';

const getUploadCustomErrMsgContent = (error: *) => {
  if (error.code === 'upload_already_exists') {
    const { measurement_id, measurement_type, extraData } = error;

    const getMeasurementInfo = (id, type) => ({
      measurementId: id,
      measurementType: type,
    });

    const { measurementId, measurementType } =
      measurement_id && measurement_type
        ? getMeasurementInfo(measurement_id, measurement_type)
        : extraData?.measurementId && extraData?.measurementType
          ? getMeasurementInfo(extraData.measurementId, extraData.measurementType)
          : {};

    return (
      <T
        message="Measurement has already been uploaded. {{ location:Click here to get to the Measurement }}"
        location={
          measurementId && measurementType ? (
            <Link to={`/measurements/${measurementType}/${measurementId}`} />
          ) : (
            ''
          )
        }
      />
    );
  }
  if (error.code === 'invalid_file') {
    return <T>Not a valid measurement file.</T>;
  }
  if (error.code === 'instrument_exists') {
    return <T>Can not merge files recorded with the same instrument.</T>;
  }
  if (error.code === 'periods_not_match') {
    return <T>Can not match files with different measurement times.</T>;
  }
  if (error.code === 'instrument_quota_exceeded') {
    return <T>{error?.message || `Uploaded file verification failed with code: ${error.code}`}</T>;
  }
  if (error.code === 'instrument_flat_rate_expired') {
    return <T>The flat rate is expired.</T>;
  }
  if (error.code === 'instrument_flat_rate_not_started_yet') {
    return <T>The flat rate has not been started yet.</T>;
  }
  if (error.code === 'instrument_flat_rate_expired_quota_exceeded') {
    return <T>The flat rate is expired and maximum quota has been exceeded.</T>;
  }
  if (error.code === 'instrument_flat_rate_not_started_yet_quota_exceeded') {
    return <T>The flat rate has not been started yet and maximum quota has been exceeded.</T>;
  }
  if (error.code === 'instrument_activation_missing') {
    return <T>You are not allowed to import measurements for this measuring instrument.</T>;
  }
  if (error.code === 'canceled') {
    return <T>The operation has been canceled.</T>;
  }
  if (error.code === 'split_upload_failed') {
    return <T>{error.message}</T>;
  }
  if (error.code === 'upload_failed') {
    return <T>{error?.message || `Uploaded file verification failed with code: ${error.code}`}</T>;
  }
  if (error.code === 'unknown' || !!error.code) {
    return <T>An unknown error occurred.</T>;
  }
};
const getUploadErrorMessage = (error: *, files: Array<*>) => {
  const content = getUploadCustomErrMsgContent(error);
  if (content) {
    // noinspection RequiredAttributes
    return (
      <ErrorMessage>
        <Message.Header>
          <T>Upload failed</T>
        </Message.Header>
        <p>
          {content} (<strong>{String(files.map((file) => file.data.name))}</strong>)
        </p>
      </ErrorMessage>
    );
  }
  return <CrudBaseErrorMessage statusError={error} defaultText={<T>Upload failed.</T>} />;
};

type Props = {
  open: boolean,
  initialMeasuringSiteId: number,
  initialMeasurement?: Measurement,
};

const STEP_ASSIGN_KEY = 'assign';
const STEP_UPLOAD_KEY = 'upload';
const STEP_PLAN_KEY = 'plan';
const STEP_PORT_LINES_KEY = 'portLines';

const uploadStateTemplate = {
  pending: false,
  cancel: false,
};

const MeasurementWizard = (props: Props) => {
  const { open, initialMeasurement = {}, initialMeasuringSiteId } = props;

  const { t } = useTranslators();
  const dispatch = useDispatch();
  const addToast = useToasts().addToast;
  const [addCrudSuccessToast] = useCrudResponseToasts(addToast);
  const { startPollingTask, getTaskProgress } = useTaskPollingHandler();

  const [updatePending, setUpdatePending] = useState(false);
  const [currentScreen, setCurrentScreen] = useState(initialMeasurement.id ? 1 : 0);

  const [measuringSiteId, setMeasuringSiteId] = useState(initialMeasuringSiteId);
  const [measurement, setMeasurement] = useState(initialMeasurement);
  const [portLines, setPortLines] = useState(undefined);

  const [validatedFileResults, setValidatedFileResults] = useState([]);
  const [timelines: Array<MeasurementTimeline>, setTimelines] = useState([]);
  const [importTracks: boolean, setImportTracks] = useState(true);
  const [canBePlanned, setCanBePlanned] = useState(false);
  const [nextButtonDisabledByPlanningScreen, setNextButtonDisabledByPlanningScreen] =
    useState(false);

  // Error Handling Begin
  const [uploadState, setUploadState] = useState(uploadStateTemplate);
  const [error, setError] = useState(undefined);
  const [errorFiles, setErrorFiles] = useState([]);
  const validFiles = validatedFileResults
    .filter((fileResult) => fileResult.isValidFile)
    .map((fileResult) => fileResult.file);
  const invalidFiles = validatedFileResults
    .filter((fileResult) => !fileResult.isValidFile)
    .map((fileResult) => fileResult.file);
  const onSetError = useCallback(
    (error: {}) => {
      setError(error);
      setErrorFiles(validFiles);
      setValidatedFileResults([]);
      setUploadState({ ...uploadStateTemplate, cancel: true });
    },
    [setError, validFiles]
  );
  // Error Handling End

  // Envelope Verification Begin
  const [lastValidatedIds, setLastValidatedIds] = useState([]);
  const validateFiles = useGlobalAction(getFileValidity);
  const [verificationResponse: Array<FileValidityData>, setVerificationResponse] =
    useState(undefined);
  const [verifyingEnvelopes, setVerifyingEnvelopes] = useState(true);
  const getShorterMeasurement = useCallback((): FileValidityData => {
    if (!verificationResponse?.length) return;
    return verificationResponse.length === 1
      ? verificationResponse[0]
      : new Date(verificationResponse[0].envelope.endTime) -
            new Date(verificationResponse[0].envelope.time) <=
          new Date(verificationResponse[1].envelope.endTime) -
            new Date(verificationResponse[1].envelope.time)
        ? verificationResponse[0]
        : verificationResponse[1];
  }, [verificationResponse]);
  const updateCanPlanMeasurement = useCallback(() => {
    const updateCanBePlanned = (value: boolean) => canBePlanned !== value && setCanBePlanned(value);
    if (!verificationResponse?.length || error) {
      updateCanBePlanned(false);
      return;
    }

    const shorterMeasurement = getShorterMeasurement();
    if (shorterMeasurement) {
      const startTime = new Date(shorterMeasurement.envelope.time);
      const endTime = new Date(shorterMeasurement.envelope.endTime);
      updateCanBePlanned((endTime - startTime) / 6e4 > 60);
      setTimelines([{ start: startTime, end: endTime, overlaps: false }]);
    }
  }, [canBePlanned, error, getShorterMeasurement, verificationResponse]);
  // Update when files uploaded
  useEffect(() => {
    const fileIds = validFiles.map(({ fileId }) => fileId);
    if (isEqual(fileIds, lastValidatedIds)) return;
    if (!fileIds.length) {
      setLastValidatedIds(fileIds);
      return;
    }
    setVerifyingEnvelopes(true);
    setLastValidatedIds(fileIds);
    setVerificationResponse(undefined);
    validateFiles(fileIds)
      .then((data: VerifiedFileEnvelopeResponse) => {
        setVerificationResponse(data.data);
      })
      .catch((error) => {
        !nextButtonDisabledByPlanningScreen && setNextButtonDisabledByPlanningScreen(true);
        onSetError(error);
      })
      .finally(() => setVerifyingEnvelopes(false));
  }, [
    lastValidatedIds,
    nextButtonDisabledByPlanningScreen,
    onSetError,
    setNextButtonDisabledByPlanningScreen,
    validFiles,
    validateFiles,
  ]);
  useEffect(() => updateCanPlanMeasurement(), [updateCanPlanMeasurement, verificationResponse]);
  // Envelope Verification End

  const updateMeasurement = useGlobalAction(actionCreators.updateMeasurement);
  const createMeasurementForSiteFromFiles = useGlobalAction(
    actionCreators.createMeasurementForSiteFromFiles
  );
  const createMeasurementForSiteFromFile = useGlobalAction(
    actionCreators.createMeasurementForSiteFromFile
  );
  const createSplitMeasurementForSiteFromFiles = useGlobalAction(
    actionCreators.createSplitMeasurementForSiteFromFiles
  );

  const measurementPortLines = measurement.configuration ? measurement.configuration.portLines : [];
  const currentPortLines = portLines ? portLines : measurementPortLines;

  const getScreenProps = (currentScreenKey: string): {} => {
    if (currentScreenKey === STEP_ASSIGN_KEY) {
      return {
        onSelectMeasuringSite: setMeasuringSiteId,
        initialMeasuringSiteId: measuringSiteId,
        deleteInitialMeasuringSiteEnabled: true,
      };
    }
    if (currentScreenKey === STEP_UPLOAD_KEY) {
      return {
        measurement,
        validatedFileResults,
        setValidatedFileResults,
        uploadState,
        setUploadState,
        uploadStateTemplate,
        setError,
        setErrorFiles,
      };
    }
    if (currentScreenKey === STEP_PLAN_KEY) {
      return {
        verificationResponse: verificationResponse,
        error,
        onSetError: onSetError,
        nextButtonDisabledByPlanningScreen: nextButtonDisabledByPlanningScreen,
        setNextButtonDisabledByPlanningScreen: setNextButtonDisabledByPlanningScreen,
        timelines: timelines,
        setTimelines: setTimelines,
        importTracks: importTracks,
        setImportTracks: setImportTracks,
        verifyingEnvelopes: verifyingEnvelopes,
        canPlan: canBePlanned,
        getShorterMeasurement: getShorterMeasurement,
      };
    }
    if (currentScreenKey === STEP_PORT_LINES_KEY) {
      return {
        snapshotImageUrl: measurement.snapshot && measurement.snapshot.url,
        snapshotImageWidth: measurement.snapshot && measurement.snapshot.width,
        snapshotImageHeight: measurement.snapshot && measurement.snapshot.height,
        portLines: currentPortLines,
        originalPortLines: measurementPortLines,
        onUpdatedPortLines: setPortLines,
      };
    }
  };

  const steps = [
    ...(!initialMeasuringSiteId
      ? [
          {
            key: STEP_ASSIGN_KEY,
            active: currentScreen === 0,
            icon: 'map pin',
            title: t('Measuring site'),
            component: (
              <SelectMeasuringSiteScreen {...getScreenProps(STEP_ASSIGN_KEY)} config={config} />
            ),
          },
        ]
      : []),
    ...(!initialMeasurement.id
      ? [
          {
            key: STEP_UPLOAD_KEY,
            active: currentScreen === (!initialMeasuringSiteId ? 1 : 0),
            icon: 'upload',
            title: t('Upload'),
            component: <UploadScreen {...getScreenProps(STEP_UPLOAD_KEY)} />,
          },
        ]
      : []),
    ...(!initialMeasurement.id
      ? [
          {
            key: STEP_PLAN_KEY,
            active: currentScreen === (!initialMeasuringSiteId ? 2 : 1),
            icon: 'edit',
            title: t('Plan'),
            component: <ImportPlanningScreen {...getScreenProps(STEP_PLAN_KEY)} />,
          },
        ]
      : []),
    ...(initialMeasurement.id && initialMeasurement.dataCount !== 0
      ? [
          {
            key: STEP_PORT_LINES_KEY,
            active: currentScreen === (initialMeasuringSiteId || initialMeasurement.id ? 3 : 2),
            icon: 'pencil',
            title: t('Draw port lines'),
            component: <EditPortLinesScreen {...getScreenProps(STEP_PORT_LINES_KEY)} />,
          },
        ]
      : []),
  ];
  const defaultDisplays = {
    [STEP_ASSIGN_KEY]: 'block',
    [STEP_UPLOAD_KEY]: 'block',
    [STEP_PLAN_KEY]: 'flex',
    [STEP_PORT_LINES_KEY]: 'block',
  };

  const isLastScreen = currentScreen === Object.values(steps).length - 1;
  const currentScreenKey = steps[currentScreen].key;
  const isNextButtonDisabled = (currentScreenKey: string): boolean => {
    if (currentScreenKey === STEP_ASSIGN_KEY) {
      return !measuringSiteId;
    }
    if (currentScreenKey === STEP_UPLOAD_KEY) {
      return !validFiles?.length;
    }
    if (currentScreenKey === STEP_PLAN_KEY) {
      return false;
    }
    if (currentScreenKey === STEP_PORT_LINES_KEY) {
      return !currentPortLines || currentPortLines.length < 2;
    }
  };

  const onMeasurementUploaded = useCallback(
    (newMeasurement: Measurement) => {
      setMeasurement(newMeasurement);

      const opts = { appearance: 'success', autoDismiss: true };
      if (isLastScreen && newMeasurement.id && !newMeasurement.alreadyExisted) {
        addToast(
          <T message={'Measurement ({{ name }}) has been created.'} name={newMeasurement.name} />,
          opts
        );
        dispatch(push(`/measurements/${newMeasurement.instrumentType}/${newMeasurement.id}`));
      }
    },
    [addToast, dispatch, isLastScreen]
  );

  const goToMeasurement = () =>
    dispatch(push(`/measurements/${measurement.instrumentType}/${measurement.id}`));

  const onUpdateMeasurement = (values: *) => {
    setUpdatePending(true);
    updateMeasurement(measurement.id, values)
      .then(() => {
        addCrudSuccessToast(
          measurement.alreadyExisted || initialMeasurement.id ? (
            <T message={'Measurement ({{ name }}) has been updated.'} name={measurement.name} />
          ) : (
            <T message={'Measurement ({{ name }}) has been created.'} name={measurement.name} />
          )
        );
        setUpdatePending(false);
      })
      .then(() => goToMeasurement())
      .catch(() => setUpdatePending(false));
  };

  const onCancel = () =>
    dispatch(push(`/${initialMeasuringSiteId ? `?measuringSite=${initialMeasuringSiteId}` : ''}`));
  const onCommit = () => {
    const portLinesChanged = !isEqual(currentPortLines, measurementPortLines);
    if (
      measurement.alreadyExisted &&
      measurement.measuringSiteId === measuringSiteId &&
      measurement.dataStart &&
      measurement.end &&
      !portLinesChanged
    ) {
      goToMeasurement();
      return;
    }

    onUpdateMeasurement({
      measuringSiteId: measuringSiteId,
      configuration: {
        ...(portLinesChanged && {
          portLines: portLines.map(({ name, x1, y1, x2, y2 }) => ({ name, x1, y1, x2, y2 })),
        }),
      },
    });
  };

  const createMeasurementFromUploadedFiles = () => {
    setUploadState({ ...uploadState, pending: true });
    (validFiles.length === 2
      ? createMeasurementForSiteFromFiles(
          measuringSiteId,
          'argos',
          validFiles[0].fileId,
          validFiles[1].fileId,
          importTracks
        )
      : createMeasurementForSiteFromFile(
          measuringSiteId,
          'argos',
          validFiles[0].fileId,
          importTracks
        )
    )
      .then((response) => {
        startPollingTask(response.taskId)
          .then((artifacts: Array<TaskArtifact>) => {
            apiClient
              .get(`/measuring/measurements/${JSON.parse(artifacts[0].text).measurement_id}/`)
              .then((response) => onMeasurementUploaded(response));
          })
          .catch((error) => onSetError(error));
      })
      .catch((response) => {
        console.log(response);
        setUploadState({
          ...uploadStateTemplate,
          pending: false,
        });
      });
  };
  const createSplitMeasurementFromUploadedFiles = () => {
    setUploadState({ ...uploadState, pending: true });
    createSplitMeasurementForSiteFromFiles(
      measuringSiteId,
      'argos',
      validFiles[0].fileId,
      validFiles.length > 1 ? validFiles[1].fileId : undefined,
      timelines,
      importTracks
    )
      .then((response) => {
        startPollingTask(response.taskId)
          .then(() => {
            addCrudSuccessToast(<T message={'Measurement(s) created.'} />);
            dispatch(
              push(`/${initialMeasuringSiteId ? `?measuringSite=${initialMeasuringSiteId}` : ''}`)
            );
          })
          .catch((error) => onSetError(error));
      })
      .catch((response) => {
        console.log(response);
        setUploadState({
          ...uploadStateTemplate,
          pending: false,
        });
      });
  };

  const nextButtonLabel = () => {
    const importOrMergeString =
      validFiles.length && currentScreenKey === STEP_PLAN_KEY
        ? ` (${validFiles.length > 1 ? 'Merge' : 'Import'})`
        : '';

    return t(`Continue${importOrMergeString}`);
  };

  const singleTimelineCoversEntireMeasurement = () => {
    const timelineStart = timelines[0].start.getTime();
    const timelineEnd = timelines[0].end.getTime();
    const shorterMeasurement = getShorterMeasurement();
    const envelopeStart = new Date(shorterMeasurement.envelope.time).getTime();
    const envelopeEnd = new Date(shorterMeasurement.envelope.endTime).getTime();

    return timelineStart <= envelopeStart && timelineEnd >= envelopeEnd;
  };

  const nextButtonAction =
    currentScreenKey === STEP_PLAN_KEY
      ? timelines.length &&
        // Check if the user is trying to import the entire measurement
        (timelines.length !== 1 || !singleTimelineCoversEntireMeasurement())
        ? createSplitMeasurementFromUploadedFiles
        : createMeasurementFromUploadedFiles
      : isLastScreen
        ? onCommit
        : () => setCurrentScreen(currentScreen + 1);

  const prevButtonAction =
    currentScreen === 0 ? (f) => f : () => setCurrentScreen(currentScreen - 1);
  const nextButtonIsDisabled = isNextButtonDisabled(currentScreenKey);

  const cancelUploadAndReset = () => {
    setUploadState({ ...uploadState, cancel: true });
    setCurrentScreen(initialMeasurement.id ? 1 : 0);
    setNextButtonDisabledByPlanningScreen(false);
    setTimelines([]);
    setImportTracks(false);
    setError(undefined);
    setErrorFiles([]);
  };

  // noinspection RequiredAttributes
  return (
    <Modal open={open} basic size="large" className="modal" onClose={onCancel}>
      <Modal.Content>
        <Segment style={{ minHeight: 600, display: 'flex', flexDirection: 'column' }}>
          <Step.Group size="tiny" fluid items={steps} />
          {uploadState.pending || updatePending ? (
            <Dimmer active={updatePending || uploadState.pending} inverted>
              <Loader size="big" indeterminate>
                <T>Preparing data</T>
                ...
                <br />
                {uploadState.pending || updatePending ? (
                  `${getTaskProgress()}%`
                ) : (
                  <div>
                    <T>This may take some time.</T>
                    ..
                  </div>
                )}
              </Loader>
            </Dimmer>
          ) : (
            <>
              <SubscreenContainer>
                {error && getUploadErrorMessage(error, errorFiles)}
                {!!invalidFiles.length && (
                  <ErrorMessage>
                    <Message.Header>
                      <T>The following files are not valid</T>:
                    </Message.Header>
                    <ul>
                      {invalidFiles.map((file) => (
                        <li key={file.id}>{file.data.name}</li>
                      ))}
                    </ul>
                  </ErrorMessage>
                )}

                {steps.map((step, index) => {
                  return (
                    <div
                      key={step.key}
                      style={{
                        flexGrow: 1,
                        display: currentScreen === index ? defaultDisplays[step.key] : 'none',
                      }}
                    >
                      {step.component}
                    </div>
                  );
                })}
              </SubscreenContainer>

              {!!validFiles.length && (
                <Segment basic>
                  <Divider />
                  <DeleteButton
                    onDelete={cancelUploadAndReset}
                    negative
                    floated="right"
                    basic
                    content={
                      <span>
                        <T>Cancel Upload and Reset</T>
                      </span>
                    }
                    disabled={!validFiles.length}
                    loading={uploadState.pending}
                    size={'tiny'}
                  />

                  <aside>
                    <h4>
                      <T>The following file(s) will be used</T>:
                    </h4>
                    <ul>
                      {validFiles.map((file) => (
                        <li key={file.id}>{file.data.name}</li>
                      ))}
                    </ul>
                  </aside>
                </Segment>
              )}
              <Divider />
              <Container textAlign="right">
                {currentScreen !== 0 && (
                  <Button
                    content={<T>Back</T>}
                    onClick={prevButtonAction}
                    disabled={updatePending}
                  />
                )}
                <Button
                  primary
                  content={nextButtonLabel()}
                  onClick={nextButtonAction}
                  disabled={
                    !!error ||
                    nextButtonIsDisabled ||
                    updatePending ||
                    (currentScreenKey === STEP_PLAN_KEY &&
                      (nextButtonDisabledByPlanningScreen || verifyingEnvelopes))
                  }
                  loading={updatePending}
                />
              </Container>
            </>
          )}
        </Segment>
      </Modal.Content>
    </Modal>
  );
};

export default MeasurementWizard;
