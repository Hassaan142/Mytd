//@flow
import React, { memo, Fragment } from 'react';

import { ConfirmDelete, DoubleConfirmDelete } from 'modules/app/components/Confirm';

type Props = {
  isOpen: boolean,
  onDelete: Function,
  onClose: Function,
  doubleConfirm: boolean,
};

const DeleteButtonConfirm = (props: Props) => {
  const { doubleConfirm, ...rest } = props;
  return (
    <Fragment>
      {doubleConfirm ? <DoubleConfirmDelete {...rest} /> : <ConfirmDelete {...rest} />}
    </Fragment>
  );
};

export default memo(DeleteButtonConfirm);
