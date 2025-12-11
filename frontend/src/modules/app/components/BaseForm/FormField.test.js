//@flow
import React from 'react';
import FormFieldPlain from './FormField';
import renderer from 'react-test-renderer';
const { it, expect } = global;

it('renders correctly', () => {
  const formProps = {
    t: (f) => f,

    values: {},
    touched: {},
    saveStatus: { id: null, pending: false },
    saveErrors: {},
    pending: false,
    isSaving: false,
    handleChange: (f) => f,
  };

  const tree = renderer
    .create(<FormFieldPlain labelPointing="left" formProps={formProps} name="name" />)
    .toJSON();
  expect(tree).toMatchSnapshot();
});
