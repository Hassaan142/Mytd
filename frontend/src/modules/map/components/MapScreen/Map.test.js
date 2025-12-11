//@flow
import React from 'react';
import { render } from '@testing-library/react';
import '@testing-library/jest-dom';
import { LionessProvider } from 'lib/lioness';

import Map from './Map';
import messages from 'i18n/messages.json';
import { getMaxBounds } from 'modules/map/util'

test('renders correctly', () => {
  const { asFragment } = render(
    <LionessProvider messages={messages} locale="en">
      <Map
        mapConfig={{ tileLayerUrl: 'url' }}
        mapProps={{
          zoom: 10,
          center: [10, 10],
          minZoom: 2,
          maxBounds: getMaxBounds(),
          maxBoundsViscosity: 1.0,
        }}
        measuringSites={[]}
        selectedMeasuringSite={{}}
        highlightedMarkers={[]}
        onSelectMeasuringSite={() => {}}
      />
    </LionessProvider>
  );
  expect(asFragment()).toMatchSnapshot();
});
