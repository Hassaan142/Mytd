//@flow
import React from 'react';
import { T } from 'lib/lioness';
import { useDecodedJwtToken } from 'modules/app/components/Root';
import * as actionCreators from 'modules/customers/actionCreators';
import { getUser } from 'modules/auth/actionCreators';
import OrganizationForm from 'modules/customers/components/OrganizationForm';
import type { Organization } from 'modules/auth/typedefs';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';
import CreateEntityScreen from 'modules/app/components/CreateEntityScreen';

type Props = {
  model: 'customer' | 'distributor',
};

const CreateOrganizationAccountScreen = ({ model }: Props) => {
  const tokenDecoded = useDecodedJwtToken();

  const currentUserEntity = useGlobalSWR(getUser(tokenDecoded.userId));
  return (
    <LoadingOrErrorWrapper swrEntity={currentUserEntity} showLoading={false}>
      <CreateEntityScreen
        model={model}
        modelName={model === 'customer' ? <T>Customer</T> : <T>Distributor</T>}
        FormComponent={OrganizationForm}
        createAction={(values: *) => actionCreators.createOrganization(model, values)}
        getOnCreateToastContent={(values: Organization, response: {}, error: boolean) =>
          error ? null : model === 'customer' ? (
            <T message={'Customer ({{ name }}) created.'} name={response.name} />
          ) : (
            <T message={'Distributor ({{ name }}) created.'} name={response.name} />
          )
        }
        onGetCreateRedirectUrl={response => {
          if (response.id) return `/${model}s/edit/${response.id}/accounts`;
          return `/${model}s`;
        }}
        backUrl={`/${model}s`}
        user={currentUserEntity.data}
        organizationType={model}
      />
    </LoadingOrErrorWrapper>
  );
};

export default CreateOrganizationAccountScreen;
