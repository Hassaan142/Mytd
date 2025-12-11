//@flow
import React from 'react';
import { Provider } from 'react-redux';
import configureStore from 'redux-mock-store';
import { MemoryRouter } from 'react-router-dom';
import renderer from 'react-test-renderer';
import { LionessProvider } from 'lib/lioness';

import messages from 'i18n/messages.json';
import SetPasswordScreen from './SetPasswordScreen';
const { it, expect } = global;

const mockStore = configureStore([])({});

it('renders correctly', () => {
  const tree = renderer
    .create(
      <Provider store={mockStore}>
        <LionessProvider messages={messages} locale="en">
          <MemoryRouter>
            <SetPasswordScreen changeStatus={{}} onChange={() => {}} onCancel={() => {}} />
          </MemoryRouter>
        </LionessProvider>
      </Provider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
