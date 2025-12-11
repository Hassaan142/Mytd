//@flow
import React from 'react';
import FormTag from './FormTag';
import renderer from 'react-test-renderer';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer.create(<FormTag />).toJSON();
  expect(tree).toMatchSnapshot();
});
