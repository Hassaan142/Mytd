//@flow
import React from 'react';
import { T } from 'lib/lioness';
import config from 'config';
import * as actionCreators from 'modules/measurements/actionCreators';
import Form from 'modules/measurements/components/MeasuringSiteForm';
import type { MeasuringSite } from 'modules/measurements/typedefs';
import CreateEntityScreen from 'modules/app/components/CreateEntityScreen';

const CreateMeasuringSiteScreen = () => (
  <CreateEntityScreen
    model="measuringSite"
    modelName={<T>Measuring site</T>}
    FormComponent={Form}
    createAction={actionCreators.createMeasuringSite}
    getOnCreateToastContent={(values: {}, response: MeasuringSite, error: boolean) =>
      error ? null : <T message={'Measuring site ({{ name }}) created.'} name={response.name} />
    }
    onGetCreateRedirectUrl={(response: MeasuringSite) => `/?measuringSite=${response.id}`}
    backUrl="/"
    config={config}
  />
);

export default CreateMeasuringSiteScreen;
