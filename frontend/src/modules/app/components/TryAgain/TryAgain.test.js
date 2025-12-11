//@flow
import React from 'react';
import renderer from 'react-test-renderer';
import { LionessProvider } from 'lib/lioness';
import TryAgain from './TryAgain';
import messages from 'i18n/messages.json';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <TryAgain isLoading={false} isError={false} onTryAgain={() => {}}>
        Children
      </TryAgain>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});

it('renders correctly in loading state', () => {
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale="en">
        <TryAgain isLoading={true} isError={false} onTryAgain={() => {}}>
          Children
        </TryAgain>
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});

it('renders correctly in error state', () => {
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale="en">
        <TryAgain isLoading={false} isError={true} onTryAgain={() => {}}>
          Children
        </TryAgain>
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
