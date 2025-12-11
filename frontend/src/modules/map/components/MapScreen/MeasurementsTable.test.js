//@flow
import React from 'react';
import { LionessProvider } from 'lib/lioness';
import renderer from 'react-test-renderer';

import MeasurementsTable from './MeasurementsTable';
import messages from 'i18n/messages.json';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale="en">
        <MeasurementsTable
          measurements={[]}
          measuringSites={[]}
          onHoverRow={() => {}}
          onExitRow={() => {}}
          onMarkMeasurement={() => {}}
          onUnmarkMeasurement={() => {}}
          onSelectMeasuringSite={() => {}}
          onGotoMeasurement={() => {}}
          onResetAllMeasurementMarkers={() => {}}
          orderingExpression={null}
        />
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
