//@flow
import React from 'react';
import FormErrorMessage from './FormErrorMessage';
import renderer from 'react-test-renderer';
const { it, expect } = global;

it('renders correctly', () => {
  const formProps = {
    t: (f) => f,
    saveErrors: {},
    hasErrors: true,
  };
  const tree = renderer.create(<FormErrorMessage formProps={formProps} />).toJSON();
  expect(tree).toMatchSnapshot();
});
