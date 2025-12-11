//@flow
import React from 'react';
import ImagePlaceholderMemo from './ImagePlaceholder';
import renderer from 'react-test-renderer';
import { LionessProvider } from 'lib/lioness';
import messages from 'i18n/messages.json';
const { it, expect } = global;

const ImagePlaceholder = ImagePlaceholderMemo.type;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale={'en'}>
        <ImagePlaceholder title="Some title" width="100%" />
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
