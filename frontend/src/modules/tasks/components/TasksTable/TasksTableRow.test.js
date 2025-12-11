import React from 'react';
import { render } from '@testing-library/react';
import '@testing-library/jest-dom';
import { ToastProvider } from 'react-toast-notifications';
import { LionessProvider } from 'lib/lioness';

import TasksTableRow from './TasksTableRow';
import messages from 'i18n/messages.json';

test('renders correctly', () => {
  const { asFragment } = render(
    <LionessProvider messages={messages} locale={'en'}>
      <ToastProvider>
        <TasksTableRow
          taskId={'abce393ae'}
          name={'name'}
          state={'state'}
          completedSteps={95}
          createdAtDate={new Date('2022-12-24T09:33:30.000Z')}
          mutateUserTasks={() => {}}
          initialTaskProgress={20}
          onTaskSucceeded={() => {}}
          onTaskCanceled={() => {}}
          taskPollingInterval={3000}
          tokenDecoded={{ isSuperuser: true }}
          tz={'Europe/Berlin'}
        />
      </ToastProvider>
    </LionessProvider>
  );
  expect(asFragment()).toMatchSnapshot();
});
