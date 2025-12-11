//@flow
import type { CrudAction } from 'lib/comms_v2/typeDefs';
import { fetchCollection, updateRecord } from 'lib/comms_v2/actionCreators';

export const getInvoices = (owner: number): CrudAction => {
  const params = owner
    ? {
        measurement_owner: owner,
      }
    : {};
  return fetchCollection('invoice', `/billing/invoices/`, params);
};

export const updateInvoices = (
  selectedInvoices: Array<number>,
  externalInvoiceNumber: string
): CrudAction => {
  return updateRecord('invoice', null, `/billing/invoices/set-invoice-number/`, {
    invoices: selectedInvoices,
    externalInvoiceNumber,
  });
};
