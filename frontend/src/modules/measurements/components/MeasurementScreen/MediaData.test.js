//@flow
import React from 'react';
import { LionessProvider } from 'lib/lioness';
import renderer from 'react-test-renderer';

import messages from 'i18n/messages.json';

import MediaData from './MediaData';
import stubs from 'lib/stubs';
import { VEHICLE_CLASSES_EUROPE } from '../../../../lib/constants';
const { it, expect } = global;

const measurement = { ...stubs.measurement };
const measuringSite = { ...stubs.measuringSite };

it('renders correctly', () => {
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale="en">
        <MediaData
          t={(f) => f}
          measurementData={stubs.measurementData}
          vehicleClasses={VEHICLE_CLASSES_EUROPE}
          filters={{}}
          measuringSite={measuringSite}
          measurement={measurement}
          mapConfig={{
            tileLayerUrl: 'test',
            attribution: 'test',
            geocoderQueryTemplate: 'test',
          }}
          configuration={{
            vehicleGroups: [],
          }}
        />
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
