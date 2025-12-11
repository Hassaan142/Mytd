//@flow
import React, { Fragment } from 'react';
import { useDispatch } from 'react-redux';
import { T } from 'lib/lioness';
import { Button } from 'semantic-ui-react';
import { useGoBack } from 'modules/app/hooks/router';

type Props = {
  disabled: boolean,
  onGoBack: Function,
};

const BackButton = ({ disabled, onGoBack }: Props) => {
  const dispatch = useDispatch();
  const onGoBackDefault = useGoBack(dispatch);
  const goBack = onGoBack || onGoBackDefault;
  return (
    <Fragment>
      <Button
        basic
        type="button"
        content={<T>Back</T>}
        icon="close"
        labelPosition="left"
        disabled={disabled}
        onClick={goBack}
      />
    </Fragment>
  );
};

export default BackButton;
