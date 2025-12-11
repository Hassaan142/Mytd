//@flow
import React from 'react';
import DatePickerFormField from './DatePickerFormField';
import { shallow } from 'enzyme';
const { it, expect } = global;

it('renders correctly', () => {
  const wrapper = shallow(<DatePickerFormField name="date" form={{ setFieldValue: () => {} }} />);
  expect(wrapper).toMatchSnapshot();
});
