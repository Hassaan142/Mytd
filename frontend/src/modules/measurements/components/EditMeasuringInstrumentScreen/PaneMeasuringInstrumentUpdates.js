//@flow
import React from 'react';
import { Tab } from 'semantic-ui-react';

import MeasuringInstrumentUpdateListScreen from '../MeasuringInstrumentUpdateListScreen';

type Props = {
  serial: string,
};

const PaneMeasuringInstrumentUpdates = ({ serial }: Props) => (
  <Tab.Pane>
    <MeasuringInstrumentUpdateListScreen serial={serial} />
  </Tab.Pane>
);

export default PaneMeasuringInstrumentUpdates;
