//@flow
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { LionessProvider } from 'lib/lioness';
import renderer from 'react-test-renderer';

import MeasurementsTableRow from './MeasurementsTableRow';
import messages from 'i18n/messages.json';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <MemoryRouter>
        <LionessProvider messages={messages} locale="en">
          <MeasurementsTableRow
            history={{}}
            measurement={{
              start: '2018-01-01T10:00:00Z',
              end: '2018-01-01T11:00:00Z',
            }}
            measuringSite={{}}
            markedMeasurements={[]}
            isMarked={true}
            onHoverMeasurement={() => {}}
            onExitMeasurement={() => {}}
            onMarkMeasurement={() => {}}
            onUnmarkMeasurement={() => {}}
            onResetAllMeasurementMarkers={() => {}}
            onSelectMeasuringSite={() => {}}
            onGotoMeasurement={() => {}}
          />
        </LionessProvider>
      </MemoryRouter>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
