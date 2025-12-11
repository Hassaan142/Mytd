//@flow
import React from 'react';
import { LionessProvider } from 'lib/lioness';
import renderer from 'react-test-renderer';
import messages from 'i18n/messages.json';
import FilterBox from './FilterBox';
import { VEHICLE_CLASSES_EUROPE } from '../../../../lib/constants';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale="en">
        <FilterBox
          vehicleOptions={[]}
          vehicleClasses={VEHICLE_CLASSES_EUROPE}
          filters={{ vehicleClasses: [] }}
          onChangeVehicleClasses={() => {}}
          onRemoveVehicleClass={() => {}}
          configuration={{ vehicleGroups: [] }}
        />
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
