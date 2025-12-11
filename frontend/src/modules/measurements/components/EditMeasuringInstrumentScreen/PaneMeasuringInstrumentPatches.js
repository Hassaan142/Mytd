//@flow
import React from 'react';
import { Tab } from 'semantic-ui-react';

import MeasuringInstrumentPatchListScreen from '../MeasuringInstrumentPatchListScreen';

type Props = {
  serial: string,
};

const PaneMeasuringInstrumentPatches = ({ serial }: Props) => (
  <Tab.Pane>
    <MeasuringInstrumentPatchListScreen serial={serial} />
  </Tab.Pane>
);

export default PaneMeasuringInstrumentPatches;
