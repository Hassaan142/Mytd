//@flow
import React, { useState } from 'react';
import { useDispatch } from 'react-redux';
import { useToasts } from 'react-toast-notifications';
import { T } from 'lib/lioness';
import { Header, Segment, Button } from 'semantic-ui-react';
import { push } from 'connected-react-router';
import { useDecodedJwtToken } from 'modules/app/components/Root';
import * as actionCreators from 'modules/auth/actionCreators';
import { getOrganization } from 'modules/customers/actionCreators';
import List from './List';
import type { Account } from 'modules/auth/typedefs';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import { useGlobalAction } from 'lib/comms_v2/nonGetActions';
import { useCrudResponseToasts } from 'modules/app/hooks/crud';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';
import { apiCaller } from 'lib/comms_v2/apiCaller';
import { retrievedTokenPair } from 'modules/auth/workflow';
import { useSWRConfig } from 'swr';

type Props = {
  organizationId: number,
  model: string,
};

const OrganizationAccountListScreen = ({ organizationId, model }: Props) => {
  const [state, setState] = useState({
    deletePending: false,
    deleteAccountID: null,
    updatePending: false,
    updateAccountID: null,
  });
  const dispatch = useDispatch();
  const { cache: swrCache } = useSWRConfig();
  const tokenDecoded = useDecodedJwtToken();
  const addToast = useToasts().addToast;
  const [addCrudSuccessToast, addCrudErrorToast] = useCrudResponseToasts(addToast);
  const userCollectionEntity = useGlobalSWR(actionCreators.getUsers(organizationId));
  const organizationEntity = useGlobalSWR(getOrganization(model, organizationId));

  const inviteUser = useGlobalAction(actionCreators.sendInvitation);
  const updateUser = useGlobalAction(actionCreators.updateUser);
  const deleteUser = useGlobalAction(actionCreators.deleteUser);

  const sendInvitation = (user: Account) =>
    inviteUser(user.id)
      .then(response => {
        addCrudSuccessToast(
          <span>
            <T>Invitation sent to</T>: {response.email}
          </span>
        );
        userCollectionEntity.mutate();
      })
      .catch(response => {
        addCrudErrorToast(response, <T>Invitation could not be sent.</T>);
        userCollectionEntity.mutate();
      });

  const activateAccount = (user: Account) => {
    setState({ ...state, updatePending: true, updateAccountID: user.id });
    updateUser(user.id, { isActive: true })
      .then(response => {
        addCrudSuccessToast(
          <span>
            <T message="Account ({{ email }}) activated." email={response.email} />
          </span>
        );
        userCollectionEntity.mutate();
        setState({ ...state, updatePending: false, updateAccountID: null });
      })
      .catch(response => {
        addCrudErrorToast(
          response,
          <T message="Account ({{ email }}) could not be activated." email={response.email} />
        );
        userCollectionEntity.mutate();
        setState({ ...state, updatePending: false, updateAccountID: null });
      });
  };

  const deactivateAccount = (user: Account) => {
    setState({ ...state, updatePending: true, updateAccountID: user.id });
    updateUser(user.id, { isActive: false })
      .then(response => {
        addCrudSuccessToast(
          <span>
            <T message="Account ({{ email }}) deactivated." email={response.email} />
          </span>
        );
        userCollectionEntity.mutate();
        setState({ ...state, updatePending: false, updateAccountID: null });
      })
      .catch(response => {
        addCrudErrorToast(
          response,
          <T message="Account ({{ email }}) could not be deactivated." email={response.email} />
        );
        userCollectionEntity.mutate();
        setState({ ...state, updatePending: false, updateAccountID: null });
      });
  };

  const deleteAccount = (user: Account) => {
    setState({ ...state, deletePending: true, deleteAccountID: user.id });
    deleteUser(user.id)
      .then(() => {
        addCrudSuccessToast(
          <span>
            <T message="Account ({{ email }}) deleted." email={user.email} />
          </span>
        );
        userCollectionEntity.mutate();
        setState({ ...state, deletePending: false, deleteAccountID: null });
      })
      .catch(response => {
        addCrudErrorToast(
          response,
          <T message="Account ({{ email }}) could not be deleted." email={user.email} />
        );
        userCollectionEntity.mutate();
        setState({ ...state, deletePending: false, deleteAccountID: null });
      });
  };

  const onGoToCreateOrganizationAccount = () => {
    const activesUsersCount = userCollectionEntity.data.filter(user => user.isActive).length;
    const activate = activesUsersCount < organizationEntity.data.maxActiveUsers;
    dispatch(push(`/${model}s/edit/${organizationId}/accounts/new?activate=${activate}`));
  };
  const onGoToOrganizationAccount = accountId =>
    dispatch(push(`/${model}s/edit/${organizationId}/accounts/edit/${accountId}`));

  const onLoginAs = (userUrl: string) => {
    const loginAsAction = actionCreators.loginAs(userUrl);

    // Make the api call
    apiCaller(loginAsAction).then(response =>
      retrievedTokenPair(response.access, response.refresh, dispatch, swrCache)
    );
  };

  const pendingAccountId =
    (state.updatePending && state.updateAccountID) ||
    (state.deletePending && state.deleteAccountID);

  return (
    <Segment basic>
      <Header>
        <T>Accounts</T>
      </Header>
      <Button
        basic
        icon="user"
        content={<T>Create new account</T>}
        onClick={onGoToCreateOrganizationAccount}
      />
      <LoadingOrErrorWrapper swrEntity={userCollectionEntity}>
        <LoadingOrErrorWrapper swrEntity={organizationEntity} showLoading={false}>
          <List
            pendingAccountId={pendingAccountId}
            entities={userCollectionEntity.data}
            tokenDecoded={tokenDecoded}
            openAccount={onGoToOrganizationAccount}
            sendInvitation={sendInvitation}
            deleteAccount={deleteAccount}
            activateAccount={activateAccount}
            deactivateAccount={deactivateAccount}
            loginAs={onLoginAs}
            organization={organizationEntity.data}
            organizationIsLoading={organizationEntity.isLoading}
          />
        </LoadingOrErrorWrapper>
      </LoadingOrErrorWrapper>
    </Segment>
  );
};

export default OrganizationAccountListScreen;
