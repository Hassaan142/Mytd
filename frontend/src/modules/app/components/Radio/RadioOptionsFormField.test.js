//@flow
import React from 'react';
import RadioOptionsFormField from './RadioOptionsFormField';
import renderer from 'react-test-renderer';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <RadioOptionsFormField
        t={(f) => f}
        value={'pdf'}
        label="Label"
        options={[{ value: 'pdf', label: 'PDF' }]}
        disabled={false}
        name="format"
        formProps={{
          setFieldValue: () => {},
        }}
      />
    )
    .toJSON();

  expect(tree).toMatchSnapshot();
});
