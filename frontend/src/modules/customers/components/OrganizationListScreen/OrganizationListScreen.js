//@flow
import React from 'react';
import { useDispatch } from 'react-redux';
import { T } from 'lib/lioness';
import { Button, Header, Segment } from 'semantic-ui-react';
import { push } from 'connected-react-router';
import * as actionCreators from 'modules/customers/actionCreators';
import { useDecodedJwtToken } from 'modules/app/components/Root';
import OrganizationsTable from 'modules/customers/components/OrganizationsTable';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';

type Props = {
  model: 'customer' | 'distributor',
};

const OrganizationListScreen = ({ model }: Props) => {
  const tokenDecoded = useDecodedJwtToken();
  const dispatch = useDispatch();
  const orgaCollectionEntity = useGlobalSWR(actionCreators.getOrganizations(model));

  const onGotoOrganization = (id: number) => dispatch(push(`/${model}s/edit/${id}`));
  const onGoToCreateOrganization = () => dispatch(push(`/${model}s/new`));

  return (
    <Segment basic>
      <Header>{model === 'customer' ? <T>Customer</T> : <T>Distributor</T>}</Header>
      {tokenDecoded.isDistributor && (
        <Button
          basic
          icon="plus"
          content={
            model === 'customer' ? <T>Create new customer</T> : <T>Create new distributor</T>
          }
          onClick={onGoToCreateOrganization}
        />
      )}
      <LoadingOrErrorWrapper swrEntity={orgaCollectionEntity}>
        <OrganizationsTable
          organizations={orgaCollectionEntity.data}
          onGotoOrganization={onGotoOrganization}
        />
      </LoadingOrErrorWrapper>
    </Segment>
  );
};

export default OrganizationListScreen;
