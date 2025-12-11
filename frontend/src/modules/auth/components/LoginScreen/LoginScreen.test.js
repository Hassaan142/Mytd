//@flow
import React from 'react';
import { Provider } from 'react-redux';
import { MemoryRouter } from 'react-router-dom';
import renderer from 'react-test-renderer';
import { LionessProvider } from 'lib/lioness';
import store from 'store';

import messages from 'i18n/messages.json';
import LoginScreen from './LoginScreen';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <Provider store={store}>
        <LionessProvider messages={messages} locale="en">
          <MemoryRouter>
            <LoginScreen
              t={() => {}}
              tokenStatus={{}}
              token="token"
              onLogin={() => {}}
              onChangeLanguage={() => {}}
            />
          </MemoryRouter>
        </LionessProvider>
      </Provider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
