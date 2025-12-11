//@flow
import React from 'react';
import FormSaveButton from './FormSaveButton';
import renderer from 'react-test-renderer';
import messages from 'i18n/messages.json';
import { LionessProvider } from 'lib/lioness';
const { it, expect } = global;

it('renders correctly', () => {
  const formProps = {
    t: (f) => f,
    isSaving: false,
  };
  const tree = renderer
    .create(
      <LionessProvider locale={'en'} messages={messages}>
        <FormSaveButton formProps={formProps} />
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
