//@flow
import React, { Fragment, useEffect, useState } from 'react';
import { useDispatch } from 'react-redux';
import { T } from 'lib/lioness';
import { Button, Header, Message } from 'semantic-ui-react';
import { push } from 'connected-react-router';
import * as authActionCreators from 'modules/auth/actionCreators';
import AccountForm from 'modules/customers/components/OrganizationAccountForm';
import { useGlobalAction } from 'lib/comms_v2/nonGetActions';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';
import { useParams } from "react-router-dom"

const ActivateUserScreen = () => {
  const [activationState, setActivationState] = useState({
    pending: false,
    response: undefined,
    error: undefined,
  });
  const dispatch = useDispatch();
  const { uid, token } = useParams();
  const [changed, setChanged] = useState(false);
  const inactiveUserEntity = useGlobalSWR(authActionCreators.getInactiveUser(uid, token));
  const activateUser = useGlobalAction(authActionCreators.confirmUser);

  useEffect(() => {
    setChanged(!!activationState.response);
  }, [activationState.response]);

  const onActivateUser = (values: *) => {
    // dispatch(authActionCreators.confirmUser(uid, token, values));
    setActivationState({ ...activationState, pending: true });
    activateUser(uid, token, values)
      .then(response => {
        setActivationState({ ...activationState, pending: false, response: response });
      })
      .catch(response =>
        setActivationState({ ...activationState, pending: false, error: response })
      );
  };
  const onCancel = () => dispatch(push(`/`));
  const errors = activationState.error || {};

  return (
    <Fragment>
      <Header style={{ marginBottom: 4 }}>
        <T>Activate account</T>
      </Header>
      {changed ? (
        <Fragment>
          <Message color="green" content={<T>Activation successful.</T>} />
          <Button basic icon="arrow left" content={<T>Back</T>} onClick={onCancel} />
        </Fragment>
      ) : (
        <LoadingOrErrorWrapper
          swrEntity={inactiveUserEntity}
          showLoading={false}
          errorFallback={<Message negative content={<T>Activation link invalid.</T>} />}
        >
          <AccountForm
            entity={inactiveUserEntity.data}
            withPassword
            isSaving={activationState.pending}
            isLoading={inactiveUserEntity.isLoading}
            isSuccess={activationState.response}
            hasErrors={Object.keys(errors).length > 0}
            saveErrors={errors}
            onSave={onActivateUser}
          />
        </LoadingOrErrorWrapper>
      )}
    </Fragment>
  );
};

export default ActivateUserScreen;
