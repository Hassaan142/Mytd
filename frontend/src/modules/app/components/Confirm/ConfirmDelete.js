//@flow
import React from 'react';
import { useTranslators } from 'lib/lioness';
import { Confirm } from 'semantic-ui-react';

type Props = {
  isOpen: boolean,
  onDelete: Function,
  onClose: Function,
  size: string,
};

const ConfirmDelete = (props: Props) => {
  const { isOpen, onDelete, onClose, size = 'fullscreen' } = props;
  const { t } = useTranslators();
  const onConfirm = () => {
    onClose();
    onDelete();
  };
  return (
    <Confirm
      size={size}
      cancelButton={t('Cancel')}
      confirmButton={t('OK')}
      header={t('Delete')}
      content={t('Are you sure?')}
      open={isOpen}
      onCancel={onClose}
      onConfirm={onConfirm}
    />
  );
};

export default ConfirmDelete;
