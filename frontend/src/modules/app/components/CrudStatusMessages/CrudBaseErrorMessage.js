//@flow
import React from 'react';
import { T } from 'lib/lioness';
import { ErrorMessage } from 'modules/app/components/StatusMessages';
import { getCrudNonFieldErrorMessages } from 'modules/app/util';

type Props = {
  statusError: *,
  defaultText: string,
};

const CrudBaseErrorMessage = (props: Props) => {
  const { statusError, defaultText } = props;
  return getCrudNonFieldErrorMessages(statusError).map((msg: string, index: number) => (
    <ErrorMessage content={msg ? <T>{msg}</T> : defaultText} key={index} />
  ));
};

export default CrudBaseErrorMessage;
