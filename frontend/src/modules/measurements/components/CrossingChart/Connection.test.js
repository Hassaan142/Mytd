//@flow
import React from 'react';
import Connection from './Connection';
import renderer from 'react-test-renderer';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <Connection
        from={[0, 0]}
        to={[0, 0]}
        translateFunction={([a, b]) => [a, b]}
        fromDirection="N"
        toDirection="S"
        width={100}
        color="black"
        activeState="normal"
        onHover={() => {}}
      />
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
