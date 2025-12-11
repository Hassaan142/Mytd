//@flow
import React from 'react';
import { getMeasurement } from 'modules/measurements/actionCreators';
import MeasurementWizard from 'modules/measurements/components/MeasurementWizard';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';
import { useParams } from 'react-router-dom';

const CreateCompleteMeasurementScreen = () => {
  const { id } = useParams();
  const measurementEntity = useGlobalSWR(getMeasurement(id));

  return (
    <LoadingOrErrorWrapper swrEntity={measurementEntity}>
      {!measurementEntity.isLoading && (
        <MeasurementWizard
          open={true}
          initialMeasurement={measurementEntity.data}
          initialMeasuringSiteId={measurementEntity.data.measuringSiteId}
        />
      )}
    </LoadingOrErrorWrapper>
  );
};

export default CreateCompleteMeasurementScreen;
