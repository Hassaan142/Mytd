//@flow
import React from 'react';
import { render } from '@testing-library/react';
import '@testing-library/jest-dom';
import { Provider } from 'react-redux';
import store from '../../../../store';
import { ToastProvider } from 'react-toast-notifications';
import { LionessProvider } from 'lib/lioness';
import EditUserScreen from './EditUserScreen';
import messages from 'i18n/messages.json';

test('renders correctly', () => {
  const user = {
    id: 0,
    url: '',
    email: '',
    firstName: '',
    lastName: '',
    honorificPrefix: '',
    honorificSuffix: '',
    organization: {
      id: 0,
      masterDataId: '',
      name: '',
      unit: '',
      timezone: '',
      homepage: '',
      logo: {
        url: '',
        width: '',
        height: '',
      },
      address: {
        street: '',
        postalCode: '',
        city: '',
        region: '',
        countryCode: '',
      },
      coordinates: {
        latitude: 0,
        longitude: 0,
      },
    },
  };

  const configuration = {
    url: 'url',
    user: 'userurl',
    dayTimes: {
      morning: ['08:00:00', '12:00:00'],
      afternoom: ['12:00:00', '18:00:00'],
      evening: ['18:00:00', '22:00:00'],
      night: ['22:00:00', '23:59:00'],
    },
  };

  const { asFragment } = render(
    <LionessProvider messages={messages} locale={'en'}>
      <ToastProvider>
        <Provider store={store}>
          <EditUserScreen
            t={(f) => f}
            user={user}
            configuration={configuration}
            onLoadUser={() => {}}
            onLoadConfiguration={() => {}}
            onSaveUser={() => {}}
            saveStatus={{ id: null, pending: false }}
            configurationSaveStatus={{ id: null, pending: false }}
            onClearSaveStatus={() => {}}
            onGotoChangeProfile={() => {}}
            onSaveConfiguration={() => {}}
          />
        </Provider>
      </ToastProvider>
    </LionessProvider>
  );
  expect(asFragment()).toMatchSnapshot();
});
