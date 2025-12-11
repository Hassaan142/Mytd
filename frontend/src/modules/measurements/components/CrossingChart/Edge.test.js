//@flow
import React from 'react';
import Edge from './Edge';
import { LionessProvider } from 'lib/lioness';
import messages from 'i18n/messages.json';
import renderer from 'react-test-renderer';
const { it, expect } = global;

it('renders correctly', () => {
  const tree = renderer
    .create(
      <LionessProvider messages={messages} locale={'en'}>
        <Edge
          t={(s) => s}
          direction="S"
          directionName="South"
          edgeData={{ S: { in: {}, out: {} } }}
          radius={10}
          isActive={false}
          incoming={10}
          outgoing={20}
          onHover={() => {}}
        />
      </LionessProvider>
    )
    .toJSON();
  expect(tree).toMatchSnapshot();
});
