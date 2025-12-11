//@flow
export type Invoice = {
  id: number,
  dataStart: string,
  dataEnd: string,
  createdAt: string,
  totalHours: number,
  ratePerHour: number,
  currencyCode: string,
  externalInvoiceNumber: string,
  measuringInstrumentSerials: number,
  measuringSiteName: string,
  measurementOwnerMasterDataId: string,
  measurementOwnerName: string,
  measurementOwnerParentDistributorMasterDataId: string,
  measurementOwnerParentDistributorName: string,
};

export type BillingMethod = 'POSTPAID' | 'FLAT_RATE' | 'ORGANIZATION_QUOTA';
