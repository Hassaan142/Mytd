//@flow
import React from 'react';
import FormDeleteButton from './FormDeleteButton';
import renderer from 'react-test-renderer';
import { LionessProvider } from 'lib/lioness';
import messages from 'i18n/messages.json';
const { it, expect } = global;

it('renders correctly', () => {
  const formProps = {
    t: (f) => f,
    isSaving: false,
    onDelete: (f) => f,
  };
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale={'en'}>
        <FormDeleteButton formProps={formProps} />
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});

it('renders correctly without confirmation dialog', () => {
  const formProps = {
    t: (f) => f,
    isSaving: false,
    onDelete: (f) => f,
  };
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale={'en'}>
        <FormDeleteButton formProps={formProps} showConfirmationDialog={false} />
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});

it('renders correctly with double confirmation dialog', () => {
  const formProps = {
    t: (f) => f,
    isSaving: false,
    onDelete: (f) => f,
  };
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale={'en'}>
        <FormDeleteButton formProps={formProps} confirmationDialogDoubleConfirm={true} />
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
