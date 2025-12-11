//@flow
import React from 'react';
import * as actionCreators from 'modules/customers/actionCreators';
import { DropdownFormField } from 'modules/app/components/Dropdown';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';

type Props = {
  modelType: 'customer' | 'customerAndDistributor' | 'distributor',
  loading?: boolean,
  disabled?: boolean,
};

const OrganizationSelect = ({ modelType, loading = false, disabled = false, ...rest }: Props) => {
  const shouldFetchDistributors = ['customerAndDistributor', 'distributor'].includes(modelType);
  const shouldFetchCustomers = ['customerAndDistributor', 'customer'].includes(modelType);

  const customerCollectionEntity = useGlobalSWR(actionCreators.getCustomers());
  const distributorCollectionEntity = useGlobalSWR(actionCreators.getDistributors());

  const distributorIsLoading = shouldFetchDistributors && distributorCollectionEntity.isLoading;
  const customerIsLoading = shouldFetchCustomers && customerCollectionEntity.isLoading;

  const distributorData = shouldFetchDistributors ? distributorCollectionEntity.data : [];
  const customerData = shouldFetchCustomers ? customerCollectionEntity.data : [];

  const isLoading = customerIsLoading || distributorIsLoading;

  const options =
    isLoading || !distributorData || !customerCollectionEntity.data
      ? []
      : [...distributorData, ...customerData].reduce(
          (acc, { name, url }) => ({ ...acc, [url]: name }),
          {}
        );
  return (
    <DropdownFormField
      {...rest}
      loading={loading || isLoading}
      disabled={disabled || isLoading}
      options={options}
    />
  );
};

export default OrganizationSelect;
