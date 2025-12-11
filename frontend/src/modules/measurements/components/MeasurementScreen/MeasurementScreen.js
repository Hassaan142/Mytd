//@flow
import React from 'react';
import { push } from 'connected-react-router';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import * as actionCreators from 'modules/measurements/actionCreators';
import { useDispatch } from 'react-redux';
import NotFound from 'modules/app/components/NotFound';
import AirGreenMeasurementScreenContent from 'modules/measurements/components/MeasurementScreen/AirGreenMeasurementScreenContent';
import ArgosMeasurementScreenContent from 'modules/measurements/components/MeasurementScreen/ArgosMeasurementScreenContent';
import { useLocation, useParams } from 'react-router-dom';
import './style.css';

const measurementContentComponents = {
  argos: ArgosMeasurementScreenContent,
  airgreen: AirGreenMeasurementScreenContent,
};

const MeasurementScreen = () => {
  const dispatch = useDispatch();
  const location = useLocation();
  const { id, instrumentType } = useParams();
  const measurementEntity = useGlobalSWR(actionCreators.getMeasurement(id, instrumentType));
  const measurement = measurementEntity.data || {};

  const measuringSiteEntity = useGlobalSWR({
    ...actionCreators.getMeasuringSite(measurement.measuringSiteId),
    fakeCall: !measurement.measuringSiteId,
  });
  const measuringSite = measuringSiteEntity.data || {};

  const onEditMeasurement = () => dispatch(push(`/measurements/${instrumentType}/${id}/edit`));
  const onEditMeasuringSite = (measuringSiteId: number) => {
    measuringSiteId
      ? dispatch(push(`/measuring-sites/${measuringSiteId}`))
      : dispatch(push(`${id}/edit`));
  };

  const onGoBack = () => dispatch(push('/'));

  if (measurement.error && measurement.error.responseCode === 404) {
    return <NotFound />;
  }

  const MeasurementScreenContent = measurementContentComponents[instrumentType];

  return (
    <MeasurementScreenContent
      id={id}
      measurementEntity={measurementEntity}
      measurement={measurement}
      measuringSiteEntity={measuringSiteEntity}
      measuringSite={measuringSite}
      onEditMeasurement={onEditMeasurement}
      onEditMeasuringSite={onEditMeasuringSite}
      onGoBack={onGoBack}
      location={location}
    />
  );
};

export default MeasurementScreen;
