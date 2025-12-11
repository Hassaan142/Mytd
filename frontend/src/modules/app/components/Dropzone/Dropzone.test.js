//@flow
import React from 'react';
import Dropzone from './Dropzone';
import { shallow } from 'enzyme';
const { it, expect } = global;

it('renders correctly', () => {
  const wrapper = shallow(<Dropzone />);
  expect(wrapper).toMatchSnapshot();
});
