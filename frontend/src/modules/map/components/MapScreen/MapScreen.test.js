//@flow
import React from 'react';
import { LionessProvider } from 'lib/lioness';
import { render, fireEvent, cleanup, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom';
import { Provider } from 'react-redux';
import { SWRConfig } from 'swr';
import { createMemoryHistory } from 'history';
import { HistoryRouter as Router } from 'redux-first-history/rr6';
import { ToastProvider } from 'react-toast-notifications';
import { setupServer } from 'msw/node';
import { http, HttpResponse } from 'msw';

import MeasurementsTable from './MeasurementsTable';
import messages from 'i18n/messages.json';
import configureStore from 'redux-mock-store';

const makeData = (start, limit) => {
  const mockMeasurements = [];
  const mockMeasuringSites = [];

  for (let i = start; i <= limit; i++) {
    mockMeasurements.push({
      dataEnd: `2024-04-11T15:05:01+02:00`,
      dataStart: `2024-04-10T15:00:00+02:00`,
      id: i,
      measuringSite: `https://api.mytrafficdata2.dcdev/v1/measuring/measuring-sites/${(i % 3) + 1}/`,
      measuringSiteId: (i % 3) + 1,
      name: `Site-${i}-Measuring`,
    });

    if (i <= start + 3) {
      mockMeasuringSites.push({
        id: i,
        url: `https://api.mytrafficdata2.dcdev/v1/measuring/measuring-sites/${i}/`,
        name: `Site-${i}-Measuring`,
        instrumentTypes: ['argos'],
        amountMeasurements: Math.floor(10 / 3),
      });
    }
  }

  return { mockMeasurements, mockMeasuringSites };
};

const { mockMeasurements: mockMeasurementsPage1, mockMeasuringSites } = makeData(1, 20);
const { mockMeasurements: mockMeasurementsPage2 } = makeData(25, 30);

const paginationState = {
  current: 1,
  last: 2,
};

export const handlers = [
  http.get('/measuring/measurements/', ({ request }) => {
    const url = new URL(request.url);

    const limit = url.searchParams.get('limit');
    const offset = url.searchParams.get('offset');
    if (limit === '10')
      if (offset === '0') return HttpResponse.json(mockMeasurementsPage1);
      else if (offset === '10') return HttpResponse.json(mockMeasurementsPage2);
  }),
  http.get('/measuring/measuring-sites/', () => {
    return HttpResponse.json(mockMeasuringSites);
  }),
];

export const server = setupServer(...handlers);

beforeAll(() => server.listen());
afterEach(() => {
  server.resetHandlers();
  cleanup();
});
afterAll(() => server.close());

const mockStore = configureStore([]);
const store = mockStore({});

const history = createMemoryHistory();

const handleGotoPage = jest.fn();

const props = {
  measurements: mockMeasurementsPage1,
  measuringSites: mockMeasuringSites,
  markedMeasurements: [],
  paginationState,
  onHoverRow: jest.fn(),
  onExitRow: jest.fn(),
  onMarkMeasurement: jest.fn(),
  onUnmarkMeasurement: jest.fn(),
  onSelectMeasuringSite: jest.fn(),
  onGotoMeasurement: jest.fn(),
  onResetAllMeasurementMarkers: jest.fn(),
  onEditMeasurement: jest.fn(),
  onDeleteMeasurement: jest.fn(),
  onEditMeasuringSite: jest.fn(),
  handleGotoPage,
  orderingExpression: null,
  setOrderingExpression: jest.fn(),
  resetPaginator: jest.fn(),
};

describe('Should render MeasurementsTable', () => {
  it('renders MeasurementsTable with pagination', async () => {
    const { queryByText, getByText, getAllByText } = render(
      <SWRConfig value={{ dedupingInterval: 0, provider: () => new Map() }}>
        <Provider store={store}>
          <LionessProvider messages={messages} locale="en">
            <Router history={history}>
              <ToastProvider>
                <MeasurementsTable {...props} />
              </ToastProvider>
            </Router>
          </LionessProvider>
        </Provider>
      </SWRConfig>
    );

    expect(getAllByText('Site-1-Measuring')[0]).toBeInTheDocument();
    expect(queryByText('Site-13-Measuring')).not.toBeInTheDocument();

    fireEvent.click(getByText('Location'));
    await waitFor(() => {
      expect(props.setOrderingExpression).toHaveBeenCalledWith('measuringSite.name');
    });

    fireEvent.click(getByText('Location'));
    await waitFor(() => {
      expect(props.setOrderingExpression).toHaveBeenCalledWith('-measuringSite.name');
    });

    fireEvent.click(getByText('Measurement date'));
    await waitFor(() => {
      expect(props.setOrderingExpression).toHaveBeenCalledWith('dataStart');
    });
  });
});
