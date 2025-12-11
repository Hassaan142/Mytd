//@flow
import React from 'react';
import BreadcrumbNavigation from './BreadcrumbNavigation';
import { shallow } from 'enzyme';
const { it, expect } = global;

it('renders correctly', () => {
  const breadcrumbs = [
    {
      key: 'foo',
      match: {
        url: 'foo',
      },
    },
    {
      key: 'bar',
      match: {
        url: 'foo',
      },
    },
  ];
  const wrapper = shallow(<BreadcrumbNavigation breadcrumbs={breadcrumbs} />);
  expect(wrapper).toMatchSnapshot();
});
