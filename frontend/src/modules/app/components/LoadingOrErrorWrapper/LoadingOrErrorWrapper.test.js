//@flow
import React from 'react';
import renderer from 'react-test-renderer';
import { LionessProvider } from 'lib/lioness';
import LoadingOrErrorWrapper from './LoadingOrErrorWrapper';
import messages from 'i18n/messages.json';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <LoadingOrErrorWrapper
        isLoading={false}
        isError={false}
        onTryAgain={() => {}}
        swrEntity={() => {}}
      >
        Children
      </LoadingOrErrorWrapper>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});

it('renders correctly in loading state', () => {
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale="en">
        <LoadingOrErrorWrapper
          isLoading={true}
          isError={false}
          onTryAgain={() => {}}
          swrEntity={() => {}}
        >
          Children
        </LoadingOrErrorWrapper>
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});

it('renders correctly in error state', () => {
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale="en">
        <LoadingOrErrorWrapper
          isLoading={false}
          isError={true}
          onTryAgain={() => {}}
          swrEntity={() => {}}
        >
          Children
        </LoadingOrErrorWrapper>
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
