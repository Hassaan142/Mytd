//@flow
import React, { Fragment } from 'react';
import { T } from 'lib/lioness';
import { Message } from 'semantic-ui-react';

type FormProps = {
  isSuccess: boolean,
};

type Props = {
  formProps: FormProps,
};

const FormSuccessMessage = (props: Props) => {
  const {
    formProps: { isSuccess },
  } = props;

  return (
    <Fragment>
      {isSuccess && <Message color="green" content={<T>Data has been saved.</T>} />}
    </Fragment>
  );
};

export default FormSuccessMessage;
