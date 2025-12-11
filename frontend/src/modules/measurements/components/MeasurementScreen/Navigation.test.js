//@flow
import React from 'react';
import renderer from 'react-test-renderer';
import Navigation from './Navigation';
import messages from 'i18n/messages.json';
import { LionessProvider } from 'lib/lioness';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale={'en'}>
        <Navigation
          t={(f) => f}
          onGoBack={() => {}}
          onCreateReport={() => {}}
          onCsvExport={() => {}}
          onEditMeasuringSite={() => {}}
          onEditMeasurement={() => {}}
        />
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
