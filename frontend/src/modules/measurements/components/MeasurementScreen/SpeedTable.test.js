//@flow
import React from 'react';
import renderer from 'react-test-renderer';
import SpeedTable from './SpeedTable';
import stubs from 'lib/stubs';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(<SpeedTable speedData={stubs.measurementData.total} />)

    .toJSON();
  expect(tree).toMatchSnapshot();
});
