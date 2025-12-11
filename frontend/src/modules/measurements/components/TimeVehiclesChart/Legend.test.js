//@flow
import React from 'react';
import Legend from './Legend';
import renderer from 'react-test-renderer';
import { LionessProvider } from 'lib/lioness';
import messages from 'i18n/messages.json';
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
