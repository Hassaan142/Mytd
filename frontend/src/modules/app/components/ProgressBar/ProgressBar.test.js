//@flow
import React from 'react';
import ProgressBar from './ProgressBar';
import renderer from 'react-test-renderer';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer.create(<ProgressBar percent={30} label="Some label" />).toJSON();
  expect(tree).toMatchSnapshot();
});
