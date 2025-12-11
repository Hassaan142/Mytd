//@flow
import React from 'react';
import UploadData from './UploadData';
import renderer from 'react-test-renderer';
import stubs from 'lib/stubs';
import { LionessProvider } from 'lib/lioness';
import messages from 'i18n/messages.json';

const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale="en">
        <UploadData measurement={stubs.measurement} />
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
