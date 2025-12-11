//@flow
import React from 'react';
import FormLabel from './FormLabel';
import renderer from 'react-test-renderer';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer.create(<FormLabel forElem="elem" display="display" />).toJSON();
  expect(tree).toMatchSnapshot();
});
