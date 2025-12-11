//@flow
import React from 'react';
import LanguageChooserPlain from './LanguageChooser';
import renderer from 'react-test-renderer';
import messages from 'i18n/messages.json';
import { LionessProvider } from 'lib/lioness';
import { Provider } from 'react-redux';
import store from '../../../../store';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <Provider store={store}>
        <LionessProvider messages={messages} locale={'en'}>
          <LanguageChooserPlain
            t={(f) => f}
            languageCode="de"
            onChangeLanguage={(f) => {}}
            compact={true}
          />
        </LionessProvider>
      </Provider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
