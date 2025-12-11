//@flow
import React from 'react';
import { shallow } from 'enzyme';
import { Provider } from 'react-redux';
import store from '../../../../store';
import EditEntityScreen from './EditEntityScreen';
const { it, expect } = global;

it('renders correctly', () => {
  const props = {
    t: (s) => s,
    id: 1,
    modelName: 'somemodel',
    getSubTitle: (s) => s,
    FormComponent: <div />,
    hideTitle: false,
    saveStatusUpdate: { pending: false },
    saveStatusCreate: { pending: false },
    entity: {},
    onClearSaveStatus: () => {},
    onLoad: () => {},
    onSave: () => {},
    onDelete: () => {},
    onGoBack: () => {},
  };
  const wrapper = shallow(
    <Provider store={store}>
      <EditEntityScreen {...props} />
    </Provider>
  );
  expect(wrapper).toMatchSnapshot();
});
