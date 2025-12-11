//@flow
import React from 'react';
import { T } from 'lib/lioness';
import config from 'config';
import * as actionCreators from 'modules/measurements/actionCreators';
import Form from 'modules/measurements/components/MeasuringSiteForm';
import type { MeasuringSite } from 'modules/measurements/typedefs';
import EditEntityScreen from 'modules/app/components/EditEntityScreen';
import { useParams } from 'react-router-dom';

const EditMeasuringSiteScreen = () => {
  const { id } = useParams();

  return (
    <EditEntityScreen
      id={id}
      model="measuringSite"
      modelName={<T>Measuring site</T>}
      getSubTitle={(entity: MeasuringSite) => (entity ? entity.name : '')}
      FormComponent={Form}
      getAction={actionCreators.getMeasuringSite}
      updateAction={actionCreators.updateMeasuringSite}
      deleteAction={actionCreators.deleteMeasuringSite}
      getOnDeleteToastContent={(entity: MeasuringSite, response: {}, error: boolean) =>
        error ? null : <T message={'Measuring site ({{ name }}) deleted.'} name={entity.name} />
      }
      onGetDeleteRedirectUrl={(response: {}) => `/`}
      backUrl="/"
      config={config}
    />
  );
};

export default EditMeasuringSiteScreen;
