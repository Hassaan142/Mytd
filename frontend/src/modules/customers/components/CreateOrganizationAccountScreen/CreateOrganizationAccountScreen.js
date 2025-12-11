//@flow
import React from 'react';
import { T } from 'lib/lioness';
import * as actionCreators from 'modules/auth/actionCreators';
import OrganizationAccountForm from 'modules/customers/components/OrganizationAccountForm';
import CreateEntityScreen from 'modules/app/components/CreateEntityScreen';
import { useParams } from 'react-router-dom';

type Props = {
  organizationModel: 'customer' | 'distributor',
  activate: boolean,
};

const CreateOrganizationAccountScreen = ({ organizationModel, activate }: Props) => {
  const { organizationId } = useParams();
  return (
    <CreateEntityScreen
      model="user"
      modelName={<T>User</T>}
      FormComponent={OrganizationAccountForm}
      createAction={(values: *) =>
        actionCreators.createUser({
          organizationId: organizationId,
          isActive: activate,
          ...values,
        })
      }
      getOnCreateToastContent={(values: {}, response: {}, error: boolean) =>
        error ? null : <T message={'User ({{ email }}) created.'} email={response.email} />
      }
      onGetCreateRedirectUrl={(response) => {
        if (response.id)
          return `/${organizationModel}s/edit/${organizationId}/accounts/edit/${response.id}`;
        return `/${organizationModel}s/edit/${organizationId}/accounts`;
      }}
      backUrl={`/${organizationModel}s/edit/${organizationId}/accounts`}
    />
  );
};

export default CreateOrganizationAccountScreen;
