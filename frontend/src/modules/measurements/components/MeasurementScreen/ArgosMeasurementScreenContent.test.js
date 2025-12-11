import React from 'react';
import { render, screen } from '@testing-library/react';
import '@testing-library/jest-dom';
import { Provider } from 'react-redux';
import { SWRConfig } from 'swr';
import ArgosMeasurementScreenContent from './ArgosMeasurementScreenContent';
import store, { history } from 'store';
import { LionessProvider } from 'lib/lioness';
import messages from 'i18n/messages.json';
import { HistoryRouter as Router } from 'redux-first-history/rr6';
import { ToastProvider } from 'react-toast-notifications';
import { setupServer } from 'msw/node';
import { http, HttpResponse } from 'msw';
import * as actionCreators from 'modules/measurements/actionCreators';
import { getConfiguration } from 'modules/auth/actionCreators';

const mockMeasurement = {
  id: 1,
  model: 'argosMeasurement',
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
  directionsPedestriansCls: ['NW', 'N'],
};
const mockMeasuringSite = { id: 1, instrumentTypes: ['argos'] };

export const handlers = [
  http.get('/measuring/measurements/argos/1/', () => {
    return HttpResponse.json(mockMeasurement);
  }),
  http.get('/measuring/measuring-sites/1', () => {
    return HttpResponse.json(mockMeasuringSite);
  }),
  http.get('/measuring/measurements/argos/1/data/detailed', () => {
    return HttpResponse.json({ detailedData: [] });
  }),
];

export const server = setupServer(...handlers);

beforeAll(() => server.listen());
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const mockFilters = {
  vehicleClasses: ['car', 'bus', 'bicycle'],
};

const renderComponent = (props) => {
  return render(
    <SWRConfig value={{ dedupingInterval: 0, provider: () => new Map() }}>
      <Provider store={store}>
        <LionessProvider messages={messages} locale="en">
          <Router history={history}>
            <ToastProvider>
              <ArgosMeasurementScreenContent {...props} />
            </ToastProvider>
          </Router>
        </LionessProvider>
      </Provider>
    </SWRConfig>
  );
};

const props = {
  id: 1,
  measurementEntity: { data: mockMeasurement, isLoading: false },
  measurement: mockMeasurement,
  measuringSiteEntity: { data: mockMeasuringSite, isLoading: false },
  measuringSite: mockMeasuringSite,
  onEditMeasurement: jest.fn(),
  onEditMeasuringSite: jest.fn(),
  onGoBack: jest.fn(),
  location: { search: '' },
};

describe('ArgosMeasurementScreenContent', () => {
  it('renders measurement screen content', () => {
    const spyUseGlobalSWR = jest.spyOn(require('lib/comms_v2/useGlobalSWR'), 'useGlobalSWR');
    const { asFragment } = renderComponent(props);
    expect(asFragment()).toMatchSnapshot();
    expect(spyUseGlobalSWR).toHaveBeenCalledTimes(6);
    expect(spyUseGlobalSWR).toHaveBeenCalledWith(getConfiguration());
    expect(spyUseGlobalSWR).toHaveBeenCalledWith(
      actionCreators.getMeasurementDataDetailed(1, 'argos', {})
    );
  });
});
