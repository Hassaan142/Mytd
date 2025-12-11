//@flow
import React from 'react';
import { T } from 'lib/lioness';
import * as actionCreators from 'modules/measurements/actionCreators';
import MeasuringInstrumentForm from 'modules/measurements/components/MeasuringInstrumentForm/MeasuringInstrumentForm';
import CreateEntityScreen from 'modules/app/components/CreateEntityScreen';

const CreateMeasuringInstrumentScreen = () => (
  <CreateEntityScreen
    model="measuringInstrument"
    modelName={<T>Measuring instrument</T>}
    FormComponent={MeasuringInstrumentForm}
    createAction={actionCreators.createMeasuringInstrument}
    getOnCreateToastContent={(values: {}, response: {}, error: boolean) =>
      error ? null : (
        <T message={'Measuring instrument ({{ serial }}) created.'} serial={response.serial} />
      )
    }
    onGetCreateRedirectUrl={() => '/measuring-instruments'}
    backUrl="/measuring-instruments"
  />
);

export default CreateMeasuringInstrumentScreen;
