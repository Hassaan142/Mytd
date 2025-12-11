//@flow
import React from 'react';
import { T } from 'lib/lioness';
import { useDispatch } from 'react-redux';
import { Tab } from 'semantic-ui-react';
import { push } from 'connected-react-router';
import * as actionCreators from 'modules/measurements/actionCreators';
import MeasuringInstrumentForm from '../MeasuringInstrumentForm';
import type { MeasuringInstrument } from 'modules/measurements/typedefs';
import EditEntityScreen from 'modules/app/components/EditEntityScreen/EditEntityScreen';

type Props = {
  serial: string,
  instrumentType: string,
};

const PaneEditMeasuringInstrument = ({ serial, instrumentType }: Props) => {
  const dispatch = useDispatch();
  return (
    <Tab.Pane>
      <EditEntityScreen
        id={serial}
        instrumentType={instrumentType}
        model="measuringInstrument"
        modelName={<T>Measuring instrument</T>}
        getSubTitle={(entity: MeasuringInstrument) =>
          entity ? `${entity.instrumentType} #${entity.serial}` : ''
        }
        FormComponent={MeasuringInstrumentForm}
        getAction={(serial: string) =>
          actionCreators.getMeasuringInstrument(serial, instrumentType)
        }
        updateAction={actionCreators.updateMeasuringInstrument}
        deleteAction={actionCreators.deleteMeasuringInstrument}
        getOnDeleteToastContent={(entity: MeasuringInstrument, response: {}, error: boolean) =>
          error ? null : (
            <T message={'Measuring instrument ({{ serial }}) deleted.'} serial={entity.serial} />
          )
        }
        onUpdateResponse={(response: MeasuringInstrument, error: boolean) => {
          !error &&
            response.serial !== serial &&
            dispatch(
              push(`/measuring-instruments/${response.instrumentType}/edit/${response.serial}`)
            );
        }}
        onGetDeleteRedirectUrl={() => `/measuring-instruments`}
        backUrl="/measuring-instruments"
      />
    </Tab.Pane>
  );
};

export default PaneEditMeasuringInstrument;
