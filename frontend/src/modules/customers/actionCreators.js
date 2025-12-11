//@flow
import type { Organization } from 'modules/auth/typedefs';
import type { CrudAction } from 'lib/comms_v2/typeDefs';
import {
  createRecord,
  deleteRecord,
  fetchCollection,
  fetchRecord,
  updateRecord,
} from '../../lib/comms_v2/actionCreators';

export const getCustomer = (id: number): CrudAction<Organization> => {
  return fetchRecord('customer', id, `/organizations/customers/${id}/`);
};

export const updateCustomer = (id: number, values: any): CrudAction<Organization> => {
  return updateRecord(
    'customer',
    id,
    `/organizations/customers/${id}/`,
    values,
    {},
    {
      method: 'PATCH',
    }
  );
};

export const createCustomer = (values: any): CrudAction<Organization> => {
  return createRecord('customer', '/organizations/customers/', values);
};

export const deleteCustomer = (id: number): CrudAction<Organization> => {
  return deleteRecord('customer', id, `/organizations/customers/${id}/`);
};

export const getCustomers = (): CrudAction<Organization> => {
  return fetchCollection('customer', `/organizations/customers/`);
};

export const getDistributor = (id: number): CrudAction<Organization> => {
  return fetchRecord('distributor', id, `/organizations/distributors/${id}/`);
};

export const updateDistributor = (id: number, values: any): CrudAction<Organization> => {
  return updateRecord(
    'distributor',
    id,
    `/organizations/distributors/${id}/`,
    values,
    {},
    {
      method: 'PATCH',
    }
  );
};

export const createDistributor = (values: any): CrudAction<Organization> => {
  return createRecord('distributor', '/organizations/distributors/', values);
};

export const deleteDistributor = (id: number): CrudAction<Organization> => {
  return deleteRecord('distributor', id, `/organizations/distributors/${id}/`);
};

export const getDistributors = (): CrudAction<Organization> => {
  return fetchCollection('distributor', `/organizations/distributors/`);
};

export const getOrganization = (
  model: 'customer' | 'distributor',
  id: number
): CrudAction<Organization> => {
  return fetchRecord(model, id, `/organizations/${model}s/${id}/`);
};

export const updateOrganization = (
  model: 'customer' | 'distributor',
  id: number,
  values: any
): CrudAction<Organization> => {
  return updateRecord(
    model,
    id,
    `/organizations/${model}s/${id}/`,
    values,
    {},
    {
      method: 'PATCH',
    }
  );
};

export const createOrganization = (
  model: 'customer' | 'distributor',
  values: any
): CrudAction<Organization> => {
  return createRecord(model, `/organizations/${model}s/`, values);
};

export const deleteOrganization = (
  model: 'customer' | 'distributor',
  id: number
): CrudAction<Organization> => {
  return deleteRecord(model, id, `/organizations/${model}s/${id}/`);
};

export const getOrganizations = (
  model?: 'customer' | 'distributor',
  fields?: Record<string, string>
): CrudAction<Organization> => {
  const baseUrl = `/organizations/${model ? `${model}s` : 'organizations'}/`;
  const queryParams = fields ? `?${new URLSearchParams(fields).toString()}` : '';
  const url = `${baseUrl}${queryParams}`;

  return fetchCollection(model, url);
};

export const deleteUser = (userId: number): CrudAction<Organization> => {
  return deleteRecord('user', userId, `/accounts/users/${userId}/`);
};
