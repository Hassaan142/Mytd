//@flow
import React from 'react';
import { LionessProvider } from 'lib/lioness';
import renderer from 'react-test-renderer';
import messages from 'i18n/messages.json';
import MeasuringInstrumentListScreen from './MeasuringInstrumentListScreen';
import { Provider } from 'react-redux';
import store from '../../../../store';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <Provider store={store}>
        <LionessProvider messages={messages} locale="en">
          <MeasuringInstrumentListScreen
            measuringInstruments={{ data: [], isLoading: false }}
            onLoadOwner={() => {}}
            onLoadMeasuringInstruments={() => {}}
            onGotoMeasuringInstrument={() => {}}
            onGoBack={() => {}}
          />
        </LionessProvider>
      </Provider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
