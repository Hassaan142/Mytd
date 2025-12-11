//@flow
import React, { Fragment, useState } from 'react';
import { useDispatch } from 'react-redux';
import { T } from 'lib/lioness';
import { Message, Button } from 'semantic-ui-react';
import { push } from 'connected-react-router';
import * as authActionCreators from 'modules/auth/actionCreators';
import { Form } from './Form';
import { useGlobalAction } from 'lib/comms_v2/nonGetActions';

const ResetPasswordScreen = () => {
  const dispatch = useDispatch();
  const [state, setState] = useState({
    isSuccess: false,
    pending: false,
    errors: {},
  });

  // Action creator
  const createResetAction = (username: string) => authActionCreators.sendResetPassword(username);
  const create = useGlobalAction(createResetAction);

  const onReset = (username: string) => {
    setState({ ...state, pending: true });
    create(username)
      .then(response => {
        // Update component state after save complete
        setState({ ...state, pending: false, isSuccess: true, errors: response });
      })
      .catch(response => {
        setState({ ...state, pending: false, isSuccess: false, errors: JSON.parse(response) });
      });
  };

  const onCancel = () => dispatch(push('/'));
  return (
    <Fragment>
      {state.isSuccess ? (
        <Fragment>
          <Message
            color="green"
            content={<T>A mail has been sent with information about resetting your password.</T>}
          />
          <Button basic icon="arrow left" content={<T>Back</T>} onClick={onCancel} />
        </Fragment>
      ) : (
        <Form
          pending={state.pending}
          saveErrors={state.errors}
          onReset={onReset}
          onCancel={onCancel}
        />
      )}
    </Fragment>
  );
};

export default ResetPasswordScreen;
