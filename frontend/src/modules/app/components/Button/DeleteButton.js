//@flow
import React, { memo, useState, Fragment } from 'react';
import { T } from 'lib/lioness';
import { Button } from 'semantic-ui-react';
import DeleteButtonConfirm from './DeleteButtonConfirm';

type Props = {
  showConfirmationDialog: boolean,
  confirmationDialogDoubleConfirm: boolean,
  onDelete: Function,
  disabled?: boolean,
  loading?: boolean,
  content?: string,
};

const DeleteButton = (props: Props) => {
  const {
    showConfirmationDialog = true,
    confirmationDialogDoubleConfirm = false,
    onDelete,
    disabled,
    loading = false,
    content = <T>Delete</T>,
    ...rest
  } = props;
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false);
  const toggleDeleteDialog = () => setDeleteDialogOpen(!deleteDialogOpen);

  return (
    <Fragment>
      {showConfirmationDialog && deleteDialogOpen && (
        <DeleteButtonConfirm
          isOpen={deleteDialogOpen}
          onClose={toggleDeleteDialog}
          onDelete={onDelete}
          doubleConfirm={confirmationDialogDoubleConfirm}
          {...rest}
        />
      )}
      <Button
        {...rest}
        basic
        negative
        content={content}
        icon="delete"
        disabled={disabled || loading}
        loading={loading}
        onClick={e => {
          e.preventDefault();
          showConfirmationDialog ? toggleDeleteDialog() : onDelete();
        }}
        type="button"
      />
    </Fragment>
  );
};

export default memo(DeleteButton);
