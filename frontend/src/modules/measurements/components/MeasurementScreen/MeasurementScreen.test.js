//@flow
import React from 'react';
import { render } from '@testing-library/react';
import '@testing-library/jest-dom';
import { LionessProvider } from 'lib/lioness';

import messages from 'i18n/messages.json';
import store, { history } from 'store';
import { Provider } from 'react-redux';
import { HistoryRouter as Router } from 'redux-first-history/rr6';

import ArgosMeasurementScreenContent from './ArgosMeasurementScreenContent';
import { ToastProvider } from 'react-toast-notifications';
import AirGreenMeasurementScreenContent from './AirGreenMeasurementScreenContent';

jest
  .useFakeTimers()
  .setSystemTime(new Date('2024-01-01'));

describe('MeasurementScreen', () => {
  it('Argos measurement screen renders correctly', () => {
    const { asFragment } = render(
      <Provider store={store}>
        <LionessProvider messages={messages} locale="en">
          <Router history={history}>
            <ToastProvider>
              <ArgosMeasurementScreenContent
                id={123}
                measurementEntity={() => {}}
                measurement={{}}
                measuringSiteEntity={() => {}}
                measuringSite={{}}
                onEditMeasurement={() => {}}
                onEditMeasuringSite={() => {}}
                onGoBack={() => {}}
                location={{}}
              />
            </ToastProvider>
          </Router>
        </LionessProvider>
      </Provider>
    );
    expect(asFragment()).toMatchSnapshot();
  });

  it('AirGreen measurement screen renders correctly', () => {
    const measurement = {
      id: 1,
      dataCount: 21263,
      dataSets: [
        {
          id: 1,
          dataStart: '2024-04-10T15:00:00+02:00',
          dataEnd: '2024-04-11T15:01:01+02:00',
          dataCount: 21263,
          uuid: '395571fa-6b78-45d0-aa9b-dc7a94f2efbe',
          directions: ['NW', 'N', 'E', 'SW'],
        },
      ],
    };

    const measuringSite = {
      id: 1,
      instrumentTypes: ['argos'],
    };

    const { asFragment } = render(
      <Provider store={store}>
        <LionessProvider messages={messages} locale="en">
          <Router history={history}>
            <ToastProvider>
              <AirGreenMeasurementScreenContent
                id={123}
                measurementEntity={() => {}}
                measurement={measurement}
                measuringSiteEntity={() => {}}
                measuringSite={measuringSite}
                onEditMeasurement={() => {}}
                onEditMeasuringSite={() => {}}
                onGoBack={() => {}}
                location={{}}
              />
            </ToastProvider>
          </Router>
        </LionessProvider>
      </Provider>
    );
    expect(asFragment()).toMatchSnapshot();
  });
});
