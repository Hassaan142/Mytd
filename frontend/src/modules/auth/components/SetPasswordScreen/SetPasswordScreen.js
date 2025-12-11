//@flow
import React, { Fragment, useEffect, useState } from 'react';
import { useDispatch } from 'react-redux';
import { T } from 'lib/lioness';
import { Button, Header, Message } from 'semantic-ui-react';
import { push } from 'connected-react-router';
import { getCrudNonFieldErrorMessages } from 'modules/app/util';
import * as authActionCreators from 'modules/auth/actionCreators';
import { Form } from 'modules/auth/components/ChangePasswordScreen';
import { useGlobalAction } from 'lib/comms_v2/nonGetActions';
import { useParams } from 'react-router-dom';

const SetPasswordFormScreen = () => {
  const dispatch = useDispatch();
  const { uid, token } = useParams();
  const [changed, setChanged] = useState(false);
  const stateTemplate = { pending: false, response: undefined, error: undefined };
  const [passwordChangeState, setPasswordChangeState] = useState(stateTemplate);
  const changePassword = useGlobalAction(authActionCreators.resetPassword);
  useEffect(() => {
    setChanged(!!passwordChangeState.response);
  }, [passwordChangeState.response]);

  const onChange = (password: string) => {
    setPasswordChangeState({ ...stateTemplate, pending: true });
    changePassword(uid, token, password)
      .then((response) =>
        setPasswordChangeState({ ...passwordChangeState, response: response, pending: false })
      )
      .catch((response) =>
        setPasswordChangeState({
          ...passwordChangeState,
          error: JSON.parse(response),
          pending: false,
        })
      );
  };
  const onCancel = () => dispatch(push(`/`));
  const errors = passwordChangeState.error || {};

  return (
    <Fragment>
      <Header style={{ marginBottom: 4 }}>{<T>Set new password</T>}</Header>
      {getCrudNonFieldErrorMessages(errors).map(
        (msg: string | null, idx: number) =>
          msg && <Message negative content={<T>{msg}</T>} key={idx} />
      )}
      {errors.password && <Message negative content={<T>{errors.password[0]}</T>} />}
      {errors.detail && <Message negative content={<T>{errors.detail}</T>} />}
      {changed ? (
        <Fragment>
          <Message color="green" content={<T>Password successfully set</T>} />
          <Button basic icon="arrow left" content={<T>Back</T>} onClick={onCancel} />
        </Fragment>
      ) : (
        <Form
          pending={passwordChangeState.pending}
          saveErrors={errors}
          onChange={onChange}
          onCancel={onCancel}
        />
      )}
    </Fragment>
  );
};

export default SetPasswordFormScreen;
