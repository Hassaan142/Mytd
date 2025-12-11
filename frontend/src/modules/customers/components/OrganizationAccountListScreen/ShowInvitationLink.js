//@flow
import React from 'react';
import { Modal } from 'semantic-ui-react';
import T from 'lib/lioness/components/T';
import CopyPasswordField from '../../../app/components/CopyPasswordField';

type Props = {
  invitationLink: string,
  email: string,
  isOpen: boolean,
  onClose: Function,
};

export const ShowInvitationLink = (props: Props) => {
  const { invitationLink, email, isOpen, onClose } = props;

  return (
    <Modal onClose={onClose} open={isOpen}>
      <Modal.Header>
        <T message="Invitation link for {{ email }}" email={email} />
      </Modal.Header>
      <Modal.Content>
        <CopyPasswordField password={invitationLink} />
      </Modal.Content>
    </Modal>
  );
};

export default ShowInvitationLink;
