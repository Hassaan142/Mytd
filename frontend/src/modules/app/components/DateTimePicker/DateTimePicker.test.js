// @flow
import React from 'react';
import DateTimePicker from './DateTimePicker';
import { shallow } from 'enzyme';
const { it, expect } = global;

it('renders correctly', () => {
  const wrapper = shallow(
    <DateTimePicker
      t={(f) => f}
      locale="de"
      tz="Europe/Berlin"
      onChangeDate={(f) => {}}
      onChangeTime={(f) => {}}
      value={new Date('2018-12-24T10:33:30.000Z')}
    />
  );
  expect(wrapper).toMatchSnapshot();
});
