//@flow
import React from 'react';
import { Tab } from 'semantic-ui-react';

import MeasuringInstrumentConfigListScreen from 'modules/measurements/components/MeasuringInstrumentConfigListScreen';

type Props = {
  serial: string,
  instrumentType: string,
};

const PaneMeasuringInstrumentConfigurations = ({ serial, instrumentType }: Props) => (
  <Tab.Pane>
    <MeasuringInstrumentConfigListScreen serial={serial} instrumentType={instrumentType} />
  </Tab.Pane>
);

export default PaneMeasuringInstrumentConfigurations;
