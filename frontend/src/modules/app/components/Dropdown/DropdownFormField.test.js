//@flow
import React from 'react';
import DropdownFormField from './DropdownFormField';
import renderer from 'react-test-renderer';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <DropdownFormField
        t={(f) => f}
        value={['1', '2', '3']}
        label="Label"
        options={{ key: 'value' }}
        multiple={false}
        disabled={false}
        name="Name"
        form={{
          setFieldValue: () => {},
        }}
      />
    )
    .toJSON();

  expect(tree).toMatchSnapshot();
});
