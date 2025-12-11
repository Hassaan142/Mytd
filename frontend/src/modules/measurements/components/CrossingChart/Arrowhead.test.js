//@flow
import React from 'react';
import Arrowhead from './Arrowhead';
import renderer from 'react-test-renderer';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(<Arrowhead isActive={false} radius={10} widths={{ in: 10, out: 10 }} />)
    .toJSON();
  expect(tree).toMatchSnapshot();
});
