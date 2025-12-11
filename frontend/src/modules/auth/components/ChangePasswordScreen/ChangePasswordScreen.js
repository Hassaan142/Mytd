//@flow
import React, { useState, Fragment } from 'react';
import { useDispatch } from 'react-redux';
import { T } from 'lib/lioness';
import { Button, Header, Segment, Message } from 'semantic-ui-react';
import { push } from 'connected-react-router';
import * as authActionCreators from 'modules/auth/actionCreators';
import { Form } from './Form';
import { useGlobalAction } from 'lib/comms_v2/nonGetActions';
import { useParams } from 'react-router-dom';

const ChangePasswordFormScreen = () => {
  const dispatch = useDispatch();
  const { id } = useParams();
  const [state, setState] = useState({
    pending: false,
    errors: {},
    changed: false,
  });

  // Action creator
  const createChangePasswordAction = (id: number, password: string) =>
    authActionCreators.changePassword(id, password);
  const changePassword = useGlobalAction(createChangePasswordAction);

  const onChange = (password: string) => {
    setState({ ...state, pending: true, changed: false });
    changePassword(id, password)
      .then((response) => {
        // Update component state after save complete
        setState({ ...state, pending: false, changed: true, errors: response });
      })
      .catch((response) => {
        setState({ ...state, pending: false, changed: false, errors: JSON.parse(response) });
      });
  };

  const onCancel = () => dispatch(push(`/user/${id}`));

  return (
    <Segment basic size="small">
      <Header style={{ marginBottom: 4 }}>
        <T>Change password</T>
      </Header>
      {state.errors.password && <Message negative content={<T>{state.errors.password[0]}</T>} />}
      {state.changed ? (
        <Fragment>
          <Message color="green" content={<T>Password successfully changed</T>} />
          <Button basic icon="arrow left" content={<T>Back</T>} onClick={onCancel} />
        </Fragment>
      ) : (
        <Form
          pending={state.pending}
          saveErrors={state.errors}
          onChange={onChange}
          onCancel={onCancel}
        />
      )}
    </Segment>
  );
};

export default ChangePasswordFormScreen;
