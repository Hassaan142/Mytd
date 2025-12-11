//@flow
import React from 'react';
import { render } from '@testing-library/react';
import '@testing-library/jest-dom';
import { LionessProvider } from 'lib/lioness';

import CompareDialog from './CompareDialog';
import messages from 'i18n/messages.json';

test('renders correctly', () => {
  const { asFragment } = render(
    <LionessProvider messages={messages} locale="en">
      <CompareDialog
        compareMeasuringSite={{}}
        measuringSites={[]}
        onClose={() => {}}
        onCompare={() => {}}
      />
    </LionessProvider>
  );
  expect(asFragment()).toMatchSnapshot();
});
