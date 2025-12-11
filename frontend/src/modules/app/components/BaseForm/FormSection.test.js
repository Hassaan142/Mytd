//@flow
import React from 'react';
import FormSection from './FormSection';
import renderer from 'react-test-renderer';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer.create(<FormSection icon="close" title="some title" />).toJSON();
  expect(tree).toMatchSnapshot();
});
