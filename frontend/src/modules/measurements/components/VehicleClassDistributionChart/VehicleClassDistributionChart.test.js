//@flow
import React from 'react';
import VehicleDistributionChartMemo from './VehicleDistributionChart';
import renderer from 'react-test-renderer';
import { LionessProvider } from 'lib/lioness';
import messages from 'i18n/messages.json';
const { it, expect } = global;

const VehicleDistributionChart = typeof VehicleDistributionChartMemo;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale={'en'}>
        <VehicleDistributionChart
          t={(f) => f}
          filters={{}}
          vehicleClasses={[]}
          measurementData={{ isLoading: true, total: { amount: 0 } }}
        />
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
