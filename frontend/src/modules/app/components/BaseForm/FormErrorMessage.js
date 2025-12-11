//@flow
import React, { Fragment } from 'react';
import { T } from 'lib/lioness';
import isEmpty from 'lodash/isEmpty';
import { CrudBaseErrorMessage } from 'modules/app/components/CrudStatusMessages';

type FormProps = {
  saveErrors: *,
  deleteErrors: *,
};

type Props = {
  formProps: FormProps,
};

const FormErrorMessage = (props: Props) => {
  const {
    formProps: { saveErrors, deleteErrors },
  } = props;

  return (
    <Fragment>
      {!isEmpty(saveErrors) && (
        <CrudBaseErrorMessage
          statusError={saveErrors}
          defaultText={<T>Data could not be saved.</T>}
        />
      )}
      {!isEmpty(deleteErrors) && (
        <CrudBaseErrorMessage
          statusError={deleteErrors}
          defaultText={<T>Data could not be deleted.</T>}
        />
      )}
    </Fragment>
  );
};

export default FormErrorMessage;
