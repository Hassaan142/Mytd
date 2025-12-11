//@flow
import React from 'react';
import Legend from './Legend';
import renderer from 'react-test-renderer';
import messages from 'i18n/messages.json';
import { LionessProvider } from 'lib/lioness';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale={'en'}>
        <Legend t={(f) => f} />
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
