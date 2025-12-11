//@flow
import React from 'react';
import LeftRight from './LeftRight';
import renderer from 'react-test-renderer';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <LeftRight>
        <LeftRight.Cell width={10}>Foo</LeftRight.Cell>
        <LeftRight.Cell width={6}>Bar</LeftRight.Cell>
      </LeftRight>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
