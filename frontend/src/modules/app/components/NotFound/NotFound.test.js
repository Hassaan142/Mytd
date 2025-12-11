//@flow
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import NotFound from './NotFound';
import renderer from 'react-test-renderer';
import messages from 'i18n/messages.json';
import { LionessProvider } from 'lib/lioness';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale={'enw'}>
        <MemoryRouter>
          <NotFound t={(f) => f} />
        </MemoryRouter>
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
