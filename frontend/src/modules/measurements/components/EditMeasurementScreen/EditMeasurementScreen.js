//@flow
import React, { Fragment, useCallback, useEffect, useMemo, useState } from 'react';
import { push } from 'connected-react-router';
import { T, useTranslators } from 'lib/lioness';
import { useDispatch } from 'react-redux';
import { useToasts } from 'react-toast-notifications';
import { Tab, Menu, Segment, Icon, Message, Dimmer, Loader } from 'semantic-ui-react';
import includes from 'lodash/includes';
import { formatDateReadable } from 'i18n/util';
import { useDecodedJwtToken } from 'modules/app/components/Root';
import EditEntityHeader from 'modules/app/components/EditEntityHeader';
import { useCrudResponseToasts as uct } from 'modules/app/hooks/crud';
import * as actionCreators from 'modules/measurements/actionCreators';
import PaneEditMeasurementProperties from './PaneEditMeasurementProperties';
import PaneEditMeasurementODMatrix from './PaneEditMeasurementODMatrix';
import PaneEditMeasurementDataSetsFormWrapper from './PaneEditMeasurementDataSetsFormWrapper';
import PaneSelectMeasuringSite from './PaneSelectMeasuringSite';
import MeasurementPortLinesForm from './MeasurementPortLinesForm';
import type { Locale } from 'typedefs';
import type { ArgosMeasurement, Measurement } from 'modules/measurements/typedefs';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';
import { useGlobalAction } from 'lib/comms_v2/nonGetActions';
import useTaskPollingHandler from 'modules/app/hooks/useTaskPollingHandler';
import { getPortLinesFromDistances } from 'modules/measurements/actionCreators';
import { useParams } from 'react-router-dom';
import { SWREntity } from 'lib/comms_v2/typeDefs';

type Props = {
  id: number,
  instrumentType: string,
  legacyMode: boolean,
};

type CrudState = {
  pending: boolean,
  updateResponse: any,
  updateError: any,
  deleteResponse: any,
  deleteError: any,
  isSuccess: boolean,
};

const getMeasurementNameOrMeasurementTime = (
  measurement: Measurement,
  locale: Locale,
  tz: string
) =>
  measurement && measurement.id
    ? measurement.name || formatDateReadable(measurement.dataStart, locale, true)
    : '';

const EditMeasurementScreen = (props: Props) => {
  const stateTemplate: CrudState = useMemo(
    () => ({
      pending: false,
      updateResponse: undefined,
      updateError: undefined,
      deleteResponse: undefined,
      deleteError: undefined,
      isSuccess: false,
    }),
    []
  );
  const [state: CrudState, setState] = useState(stateTemplate);
  const { legacyMode } = props;
  const { id, instrumentType } = useParams();
  const { locale, t } = useTranslators();
  const tokenDecoded = useDecodedJwtToken();
  const dispatch = useDispatch();
  const addToast = useToasts().addToast;
  const [addCrudSuccessToast, addCrudErrorToast] = uct(addToast);
  const measurementEntity: SWREntity<ArgosMeasurement> = useGlobalSWR(
    actionCreators.getMeasurement(id, instrumentType)
  );
  const measurementEntityMutate = measurementEntity.mutate;
  const updateMeasurement = useGlobalAction(actionCreators.updateMeasurement);
  const deleteMeasurement = useGlobalAction(actionCreators.deleteMeasurement);
  const updateMeasurementData = useGlobalAction(actionCreators.updateMeasurementData);
  const inferPortLinesFromDistanceLine = useGlobalAction(getPortLinesFromDistances);
  const [isDataUpdate, setIsDataUpdate] = useState(false);
  const { startPollingTask, getTaskProgress } = useTaskPollingHandler();
  const measurement: ArgosMeasurement = measurementEntity.data || {};
  const measurementIsValid =
    measurement.isMergeValid && measurement.directionsValid && !measurement.dataIsStale;
  const isLoading = measurementEntity.isLoading || state.pending;

  const clearStateStatus = useCallback(
    (toInitial: true) => {
      toInitial && setState(stateTemplate);

      !toInitial &&
        setState({
          ...state,
          updateError: undefined,
          createResponse: undefined,
          updateResponse: undefined,
          deleteResponse: undefined,
        });
    },
    [state, stateTemplate]
  );

  const getMeasurementName = useCallback(
    (measurement: Measurement) =>
      getMeasurementNameOrMeasurementTime(measurement, locale, tokenDecoded.timezone),
    [locale, tokenDecoded.timezone]
  );

  const startDataUpdateTaskStatusPolling = useCallback(
    (taskId: number) => {
      startPollingTask(taskId)
        .then(() => {
          addCrudSuccessToast(<T message={'Measurement data updated.'} />);
          setState({ ...state, pending: false });
        })
        .then(() => measurementEntityMutate)
        .then(() => dispatch(push(`/measurements/${instrumentType}/${id}`)))
        .catch((error) => {
          const updateError = [{ message: t('Track counting failed.') }];
          setState({ ...state, pending: false, updateError: updateError, isSuccess: false });
        });
    },
    [
      addCrudSuccessToast,
      dispatch,
      id,
      instrumentType,
      measurementEntityMutate,
      startPollingTask,
      state,
      t,
    ]
  );

  const updateDataIfNecessary = useCallback(
    (measurementResponse: Measurement) => {
      if (
        !measurementResponse.dataIsStale ||
        !measurementResponse.directionsValid ||
        !measurementResponse.isMergeValid
      ) {
        return;
      }
      setState({ ...state, pending: true });
      setIsDataUpdate(true);
      updateMeasurementData(id, instrumentType, legacyMode)
        .then((response) => {
          startDataUpdateTaskStatusPolling(response.taskId);
        })
        .catch((response) => {
          setState({ ...state, pending: false, updateError: response, isSuccess: false });
        });
    },
    [id, instrumentType, startDataUpdateTaskStatusPolling, state, updateMeasurementData, legacyMode]
  );

  useEffect(() => {
    if (measurement.updateDataTaskId && !isDataUpdate) {
      setState({ ...state, pending: true });
      setIsDataUpdate(true);
      startDataUpdateTaskStatusPolling(measurement.updateDataTaskId);
    }
  }, [isDataUpdate, measurement.updateDataTaskId, startDataUpdateTaskStatusPolling, state]);

  const onUpdateMeasurement = useCallback(
    (values: *) => {
      // Use function with setState in this function to avoid over-writing different state updates
      // with an older state since so many are being called together
      clearStateStatus();
      setState((prevState) => ({ ...prevState, pending: true }));

      updateMeasurement(id, instrumentType, values)
        .then((response) => {
          measurementEntity.mutate();
          setState((prevState) => ({
            ...prevState,
            pending: false,
            updateResponse: response,
            isSuccess: true,
          }));
          updateDataIfNecessary(response);
        })
        .catch((response) => {
          setState((prevState) => ({
            ...prevState,
            pending: false,
            updateError: response,
            isSuccess: false,
          }));
        });
    },
    [
      clearStateStatus,
      id,
      instrumentType,
      measurementEntity,
      state,
      updateDataIfNecessary,
      updateMeasurement,
    ]
  );

  const onDeleteMeasurement = useCallback(() => {
    if (!measurement.canBeDeleted) return;
    clearStateStatus();
    setState({ ...state, pending: true });
    deleteMeasurement(id, instrumentType)
      .then((response) => {
        addCrudSuccessToast(
          <T
            message={'Measurement ({{ name }}) deleted.'}
            name={getMeasurementName(measurementEntity.data)}
          />
        );
        setState({ ...state, pending: false, deleteResponse: response, isSuccess: true });
      })
      .then(() => dispatch(push(`/`)))
      .catch((response) => {
        addCrudErrorToast(response, <T>Measurement could not be deleted.</T>);
        setState({ ...state, pending: false, deleteError: response, isSuccess: false });
      });
  }, [
    addCrudErrorToast,
    addCrudSuccessToast,
    clearStateStatus,
    deleteMeasurement,
    dispatch,
    getMeasurementName,
    id,
    instrumentType,
    measurement.canBeDeleted,
    measurementEntity.data,
    state,
  ]);

  const oninferPortLinesFromDistanceLine = useCallback(
    (distances) => {
      return inferPortLinesFromDistanceLine(distances, id, instrumentType);
    },
    [id, inferPortLinesFromDistanceLine, instrumentType]
  );

  const onGoBack = useCallback(
    () => dispatch(push(`/measurements/${instrumentType}/${id}`)),
    [dispatch, id, instrumentType]
  );

  const panes = [
    {
      menuItem: (
        <Menu.Item disabled={isLoading} key="properties">
          <Icon name="edit" />
          <T>Properties</T>
        </Menu.Item>
      ),
      render: () => (
        <PaneEditMeasurementProperties
          measurementEntity={measurementEntity}
          onSave={onUpdateMeasurement}
          onDelete={onDeleteMeasurement}
          onGoBack={onGoBack}
          crudState={state}
        />
      ),
    },
    {
      menuItem: (
        <Menu.Item disabled={isLoading} key="measuringSite">
          <Icon name="map" />
          <T>Change measuring site</T>
        </Menu.Item>
      ),
      render: () => (
        <PaneSelectMeasuringSite
          measurementEntity={measurementEntity}
          onSave={onUpdateMeasurement}
          crudState={state}
          clearStateStatus={clearStateStatus}
        />
      ),
    },
    ...(measurement.dataSources && includes(measurement.dataSources, 'upload')
      ? [
          {
            menuItem: (
              <Menu.Item disabled={isLoading} key="portLines">
                <Icon name="pencil" />
                <T>Edit port lines</T>
                {!measurement.directionsValid && <Icon name="exclamation" color="red" />}
              </Menu.Item>
            ),
            render: () => (
              <PaneEditMeasurementDataSetsFormWrapper
                key="panePortLines"
                measurementEntity={measurementEntity}
                onSave={onUpdateMeasurement}
                FormComponent={MeasurementPortLinesForm}
                getIsDataSetValid={(dataSet) => dataSet.directionsValid}
                crudState={state}
                clearStateStatus={clearStateStatus}
                inferPortLinesFromDistanceLine={oninferPortLinesFromDistanceLine}
                forceLegacyLinesEditor={legacyMode}
              />
            ),
          },
          ...(measurement.isMerge
            ? [
                {
                  menuItem: (
                    <Menu.Item disabled={isLoading} key="odMatrix">
                      <Icon name="th large" />
                      <T>OD Matrix</T>
                      {!measurement.isMergeValid && <Icon name="exclamation" color="red" />}
                    </Menu.Item>
                  ),
                  // eslint-disable-next-line
                  render: () => (
                    <PaneEditMeasurementODMatrix
                      measurementEntity={measurementEntity}
                      onSave={onUpdateMeasurement}
                      crudState={state}
                    />
                  ),
                },
              ]
            : []),
        ]
      : []),
  ];

  return (
    <Segment basic>
      {isDataUpdate && state.pending && (
        <Dimmer active={isDataUpdate && state.pending} page>
          <Loader size="big" indeterminate>
            <T>Data is calculated.</T>
            <br />
            <T>This may take some time.</T>
            ..
            <br />
            {getTaskProgress()}%
          </Loader>
        </Dimmer>
      )}
      <LoadingOrErrorWrapper swrEntity={measurementEntity} showLoading={false}>
        <EditEntityHeader
          modelName={<T>Measurement</T>}
          title={getMeasurementName(measurement)}
          isLoading={!measurement}
        />
        {!isLoading && !measurementIsValid && (
          <Fragment>
            <Message warning>
              <Message.Header>
                <T>Measurement set up required.</T>
              </Message.Header>
              <div>
                <T>Please follow the steps below to finish measurement set up</T>:
                <ul>
                  {!measurement.directionsValid && (
                    <li>
                      <T>Verify the directions in the &quot;Edit port lines&quot; tab.</T>
                    </li>
                  )}
                  {!measurement.isMergeValid && (
                    <li>
                      <T>Complete the settings in the &quot;OD Matrix&quot; tab.</T>
                    </li>
                  )}
                  {measurement.dataIsStale && (
                    <li>
                      <T>
                        Measurement data is not valid any more. Please confirm the settings in the
                        &quot;Edit port lines&quot; tab.
                      </T>
                    </li>
                  )}
                </ul>
              </div>
            </Message>
          </Fragment>
        )}
        <Tab
          panes={panes}
          onTabChange={() => {
            clearStateStatus();
          }}
        />
      </LoadingOrErrorWrapper>
    </Segment>
  );
};

export default EditMeasurementScreen;
