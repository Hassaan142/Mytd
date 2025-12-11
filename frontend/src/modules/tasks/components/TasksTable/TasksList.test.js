import React from 'react';
import { render } from '@testing-library/react';
import '@testing-library/jest-dom';
import { LionessProvider } from 'lib/lioness';
import { ToastProvider } from 'react-toast-notifications';
import TasksList from './TasksList';
import messages from 'i18n/messages.json';

test('renders correctly', () => {
  const { asFragment } = render(
    <LionessProvider messages={messages} locale={'en'}>
      <ToastProvider>
        <TasksList
          userTasks={[
            {
              taskId: '1896944b-d55f-48f1-a4c6-b28e3f194760',
              name: 'Import example.argos',
              state: 'Succeeded',
              stateText: ['S', 'u', 'c', 'c', 'e', 'e', 'd', 'e', 'd'],
              completedSteps: 100,
              totalSteps: 100,
              attempts: 1,
              created: '2022-09-23T15:31:38.785909+02:00',
              modified: '2022-09-23T15:31:40.007891+02:00',
              artifacts: [
                {
                  name: 'Output',
                  created: '2022-09-23T15:31:39.995831+02:00',
                  modified: '2022-09-23T15:31:39.995831+02:00',
                  file: '',
                  text: '{"measurement_id": 34}',
                  url: '',
                },
              ],
            },
            {
              taskId: 'dc9ae9d0-b704-43e7-94b3-3a9fc410e17a',
              name: 'Import example.argos',
              state: 'Failed',
              stateText: ['F', 'a', 'i', 'l', 'e', 'd'],
              completedSteps: 0,
              totalSteps: 100,
              attempts: 1,
              created: '2022-09-23T15:10:26.030788+02:00',
              modified: '2022-09-23T15:10:26.140706+02:00',
              artifacts: [
                {
                  name: 'Error',
                  created: '2022-09-23T15:10:26.137681+02:00',
                  modified: '2022-09-23T15:10:26.137681+02:00',
                  file: '',
                  text: '{"code": "instrument_activation_missing"}',
                  url: '',
                },
              ],
            },
          ]}
          activeFilter={'all'}
          tokenDecoded={{ isSuperuser: true }}
          tz={'Europe/Berlin'}
        />
      </ToastProvider>
    </LionessProvider>
  );
  expect(asFragment()).toMatchSnapshot();
});
