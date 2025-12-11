//@flow
import React from 'react';
import MeasuringInstrumentsTable from './MeasuringInstrumentsTable';

import renderer from 'react-test-renderer';
import messages from 'i18n/messages.json';
import { LionessProvider } from 'lib/lioness';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale={'en'}>
        <MeasuringInstrumentsTable
          t={(f) => f}
          measuringInstruments={{ data: [] }}
          onGotoMeasuringInstrument={() => {}}
          tokenDecoded={{ isSuperuser: true }}
        />
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
