//@flow
import React from 'react';
import { LionessProvider } from 'lib/lioness';
import renderer from 'react-test-renderer';

import MarkedMeasurementsFilter from './MarkedMeasurementsFilter';
import messages from 'i18n/messages.json';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale="en">
        <MarkedMeasurementsFilter
          locale="de"
          measurements={[]}
          markedMeasurements={[]}
          measuringSites={[]}
          onRemoveMarkedMeasurement={() => {}}
        />
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
