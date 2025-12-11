//@flow
import React from 'react';
import * as actionCreators from 'modules/auth/actionCreators';
import { DropdownFormField } from 'modules/app/components/Dropdown';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';

type Props = {
  organizationId: number,
  loading: boolean,
  disabled: boolean,
};

const UserSelect = ({ organizationId, loading, disabled, ...rest }: Props) => {
  const userCollectionEntity = useGlobalSWR(actionCreators.getUsers(organizationId));
  const options =
    !userCollectionEntity.isLoading && userCollectionEntity.data
      ? userCollectionEntity.data.reduce((acc, { email, url }) => ({ ...acc, [url]: email }), {})
      : [];

  return (
    <LoadingOrErrorWrapper swrEntity={userCollectionEntity} showLoading={false}>
      <DropdownFormField
        {...rest}
        loading={loading || userCollectionEntity.isLoading}
        disabled={disabled || userCollectionEntity.isLoading}
        options={options}
      />
    </LoadingOrErrorWrapper>
  );
};

export default UserSelect;
