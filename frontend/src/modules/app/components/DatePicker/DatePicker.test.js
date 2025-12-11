//@flow
import React from 'react';
import DatePicker from './DatePicker';
import { shallow } from 'enzyme';
const { it, expect } = global;

it('renders correctly', () => {
  const wrapper = shallow(
    <DatePicker t={(f) => f} disabled={false} locale="de" tz="Europe/Berlin" onChange={(d) => {}} />
  );
  expect(wrapper).toMatchSnapshot();
});
