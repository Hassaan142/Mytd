//@flow
import React from 'react';
import renderer from 'react-test-renderer';
import { LionessProvider } from 'lib/lioness';
import messages from 'i18n/messages.json';
import OrganizationListScreen from './OrganizationListScreen';
import { Provider } from 'react-redux';
import store from 'store';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <Provider store={store}>
        <LionessProvider messages={messages} locale="en">
          <OrganizationListScreen onLoadCustomers={(f) => f} customers={{ isLoading: false }} />
        </LionessProvider>
      </Provider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
