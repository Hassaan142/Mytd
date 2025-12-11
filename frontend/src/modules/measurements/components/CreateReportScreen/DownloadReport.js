//@flow
import React from 'react';
import { T } from 'lib/lioness';
import { Icon, Modal, Button } from 'semantic-ui-react';
import { Centered } from './Styled';

type Props = {
  url: string,
  isOpen: boolean,
  onClose: Function,
};

export const DownloadReport = (props: Props) => {
  const { url, isOpen, onClose } = props;

  const downloadReport = e => {
    e.stopPropagation();
    window.open(url, '_blank');
    onClose();
  };

  return (
    <Modal
      onClose={onClose}
      open={isOpen}
      closeOnDocumentClick={true}
      closeIcon={<Icon name="close" />}
    >
      <Centered>
        {url && (
          <Button positive as="a" onClick={downloadReport}>
            <T>Download report</T>
          </Button>
        )}
      </Centered>
    </Modal>
  );
};
export default DownloadReport;
