//@flow
import React from 'react';
import { T } from 'lib/lioness';
import { Button, Header, Icon, Modal } from 'semantic-ui-react';

type Props = {
  onReloadApp: Function,
};

const LoadingError = (props: Props) => {
  const { onReloadApp } = props;
  return (
    <Modal open={true} onClose={onReloadApp}>
      <Header>
        <Icon name="alarm" />
        <Header.Content>
          <T>Error</T>
        </Header.Content>
      </Header>
      <Modal.Content>
        <h4>
          <T>
            An error occurred during the loading process. The application needs to be restarted.
          </T>
        </h4>
      </Modal.Content>
      <Modal.Actions>
        <Button color="green" onClick={onReloadApp} inverted>
          <T>Restart</T>
        </Button>
      </Modal.Actions>{' '}
    </Modal>
  );
};

export default LoadingError;
