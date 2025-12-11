//@flow
import React, { useState } from 'react';
import { useTranslators } from 'lib/lioness';
import { Button, Checkbox, Modal } from 'semantic-ui-react';

type Props = {
  isOpen: boolean,
  onDelete: Function,
  onClose: Function,
};

const DoubleConfirmDelete = (props: Props) => {
  const { isOpen, onDelete, onClose } = props;
  const { t } = useTranslators();
  const [deleteDialogConfirm, setDeleteDialogConfirm] = useState(false);
  const toggleDeleteConfirm = () => setDeleteDialogConfirm(!deleteDialogConfirm);
  const onConfirm = () => {
    onClose();
    onDelete();
  };
  return (
    <Modal open={isOpen} onClose={onClose}>
      <Modal.Header>{t('Delete')}</Modal.Header>
      <Modal.Content>
        <Checkbox label={t('Are you sure?')} onClick={toggleDeleteConfirm} />
      </Modal.Content>
      <Modal.Actions>
        <Button onClick={onClose}>{t('Cancel')}</Button>
        <Button onClick={onConfirm} primary disabled={!deleteDialogConfirm}>
          {t('OK')}
        </Button>
      </Modal.Actions>
    </Modal>
  );
};

export default DoubleConfirmDelete;
