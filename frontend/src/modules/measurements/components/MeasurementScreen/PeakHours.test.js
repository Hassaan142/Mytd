//@flow
import React from 'react';
import renderer from 'react-test-renderer';
import PeakHours from './PeakHours';
import { LionessProvider } from 'lib/lioness';
import messages from 'i18n/messages.json';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale={'en'}>
        <PeakHours
          t={(f) => f}
          onGoBack={() => {}}
          onEditMeasurement={() => {}}
          locale="de"
          measurementData={{ isLoading: true }}
        />
      </LionessProvider>
    )

    .toJSON();
  expect(tree).toMatchSnapshot();
});
