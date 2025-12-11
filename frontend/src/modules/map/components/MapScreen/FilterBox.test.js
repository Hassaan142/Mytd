//@flow
import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import '@testing-library/jest-dom';
import { LionessProvider } from 'lib/lioness';

import FilterBox from './FilterBox';
import messages from 'i18n/messages.json';

const mockProps = {
  addressResults: [],
  geocoderQueryTemplate: '',
  measuringSites: [],
  measurements: [],
  markedMeasurements: [],
  onSetAddress: jest.fn(),
  onSetAddressResults: jest.fn(),
  onCloseGeocoderDropdown: jest.fn(),
  onSetDateRange: jest.fn(),
  onAddMarkedMeasurement: jest.fn(),
  onRemoveMarkedMeasurement: jest.fn(),
  onGotoComparison: jest.fn(),
  isSuperuser: true,
  selectedOrganization: 1,
  organizationCollectionEntity: {
    isLoading: false,
    data: [
      { id: 1, name: 'Organization 1' },
      { id: 2, name: 'Organization 2' },
    ],
  },
  onCreateMeasuringSite: jest.fn(),
  onSelectMeasuringSite: jest.fn(),
  onUploadMeasurementFile: jest.fn(),
  onEditMeasuringSite: jest.fn(),
  onDuplicateMeasuringSite: jest.fn(),
  setSelectedOrganization: jest.fn(),
  setOffset: jest.fn(),
  resetPaginator: jest.fn(),
};

describe('FilterBox component', () => {
  it('renders correctly', () => {
    const { asFragment } = render(
      <LionessProvider messages={messages} locale="en">
        <FilterBox {...mockProps} />
      </LionessProvider>
    );
    expect(asFragment()).toMatchSnapshot();
  });

  it('dropdown shows list of organizations', () => {
    render(
      <LionessProvider messages={messages} locale="en">
        <FilterBox {...mockProps} />
      </LionessProvider>
    );

    expect(screen.getByTestId("list-organization")).toHaveAttribute("name", "organization filter");
    const dropdown = screen.getByTestId("list-organization")
  
    fireEvent.click(dropdown);
    const option1 = screen.queryAllByText('Organization 1');
    const option2 = screen.queryAllByText('Organization 2');

    expect(option1[0]).toBeInTheDocument();
    expect(option2[0]).toBeInTheDocument();
  });

  it('selecting an organization updates the selected organization', () => {
    render(
      <LionessProvider messages={messages} locale="en">
        <FilterBox {...mockProps} />
      </LionessProvider>
    );

    const dropdown = screen.getByRole('listbox');
    fireEvent.click(dropdown);

    const option2 = screen.queryAllByText('Organization 2');
    fireEvent.click(option2[0]);

    expect(mockProps.setSelectedOrganization).toHaveBeenCalledWith(2);
  });
});
