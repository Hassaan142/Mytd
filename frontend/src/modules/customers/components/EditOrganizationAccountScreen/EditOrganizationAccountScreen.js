//@flow
import React, { Fragment } from 'react';
import toNumber from 'lodash/toNumber';
import { T } from 'lib/lioness';
import ViewEntityScreen from 'modules/app/components/ViewEntityScreen';
import { useDecodedJwtToken } from 'modules/app/components/Root';
import { getUser } from 'modules/auth/actionCreators';
import * as actionCreators from 'modules/auth/actionCreators';
import OrganizationAccountForm from 'modules/customers/components/OrganizationAccountForm';
import AccountDisplay from './AccountDisplay';
import type { Account } from 'modules/auth/typedefs';
import EditEntityScreen from 'modules/app/components/EditEntityScreen';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import { useParams } from 'react-router-dom';

export type Props = {
  organizationModel: 'customer' | 'distributor',
};

const EditOrganizationAccountScreen = ({ organizationModel }: Props) => {
  const { id, organizationId } = useParams();
  const tokenDecoded = useDecodedJwtToken();
  const userEntity = useGlobalSWR(getUser(id));
  const entityProps = {
    id,
    model: 'user',
    modelName: <T>User</T>,
    getSubTitle: (entity: Account) => (entity ? entity.email : ''),
    getAction: (id: number) => actionCreators.getUser(id, organizationId),
    backUrl: `/${organizationModel}s/edit/${organizationId}/accounts`,
  };
  return (
    <Fragment>
      {(userEntity.data && userEntity.data.dateConfirmed) ||
      toNumber(id) === tokenDecoded.userId ? (
        <ViewEntityScreen {...entityProps} DisplayComponent={AccountDisplay} />
      ) : (
        <EditEntityScreen
          {...entityProps}
          FormComponent={OrganizationAccountForm}
          updateAction={actionCreators.updateUser}
          deleteAction={actionCreators.deleteUser}
          getOnDeleteToastContent={(values: {}, response: {}, error: boolean) =>
            error ? null : <T message={'User ({{ email }}) deleted.'} email={values.email} />
          }
        />
      )}
    </Fragment>
  );
};

export default EditOrganizationAccountScreen;
