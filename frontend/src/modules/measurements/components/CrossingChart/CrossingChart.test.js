//@flow
import React from 'react';
import CrossingChart from './CrossingChart';
import renderer from 'react-test-renderer';
import messages from 'i18n/messages.json';
import { LionessProvider } from 'lib/lioness';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale={'en'}>
        <CrossingChart
          t={(s) => s}
          size={10}
          measurement={{}}
          measurementData={{ isLoading: true }}
        />
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
