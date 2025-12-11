import React from 'react';
import SpeedChartMemo from './SpeedChart';
import renderer from 'react-test-renderer';
import { LionessProvider } from 'lib/lioness';
import messages from 'i18n/messages.json';
const { it, expect } = global;

const SpeedChart = typeof SpeedChartMemo;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale={'en'}>
        <SpeedChart
          t={(f) => f}
          color="#000"
          from="N"
          to="S"
          measurementData={{ isLoading: true, samples: [] }}
        />
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
