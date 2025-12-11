//@flow
import React from 'react';
import TimeVehiclesChartMemo from './TimeVehiclesChart';
import renderer from 'react-test-renderer';
import messages from 'i18n/messages.json';
import { LionessProvider } from 'lib/lioness';
const { it, expect } = global;

it('renders correctly', () => {
  const data = {
    CAR: ['2018-01-01T10:00:00+00:00', 10],
  };
  const filters = {
    vehicleClasses: [],
    start: '2018-01-01T10:00:00+00:00',
    end: '2018-01-01T10:00:00+00:00',
  };

  const TimeVehiclesChart = typeof TimeVehiclesChartMemo;

  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale={'en'}>
        <TimeVehiclesChart
          t={(f) => f}
          data={data}
          filters={filters}
          onChangeTimeInterval={(f) => f}
          onUnsetTimeInterval={(f) => f}
          measurementData={[]}
          configuration={{}}
        />
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
