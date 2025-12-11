//@flow
import React from 'react';
import renderer from 'react-test-renderer';
import Toggle from './Toggle';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer.create(<Toggle>{(isOpen, onClick) => <div />}</Toggle>).toJSON();
  expect(tree).toMatchSnapshot();
});
