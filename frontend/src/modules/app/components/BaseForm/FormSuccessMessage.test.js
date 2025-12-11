//@flow
import React from 'react';
import FormSuccessMessage from './FormSuccessMessage';
import renderer from 'react-test-renderer';
import { LionessProvider } from 'lib/lioness';
import messages from 'i18n/messages.json';

const { it, expect } = global;

it('renders correctly', () => {
  const formProps = {
    t: (f) => f,
    isSuccess: true,
  };
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale={'en'}>
        <FormSuccessMessage formProps={formProps} />
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
