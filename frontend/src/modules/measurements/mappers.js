//@flow
import type { ReportParameters, ReportParametersRequest } from './typedefs';

const reportParametersToRequest = (values: ReportParameters): ReportParametersRequest => {
  const {
    authorStreet,
    authorPostalCode,
    authorCity,
    authorCountry,
    authorEmail,
    authorPhone,
    authorInstitution,
    authorLogoKey,
    weekdays,
    configStartDate,
    configStartTime,
    configEndDate,
    configEndTime,
    configTimeInterval,
    configVehicleClasses,
  } = values;

  return {
    configStartDate: configStartDate ? configStartDate.toISOString() : '',
    configEndDate: configEndDate ? configEndDate.toISOString() : '',
    configStartTime: configStartTime,
    configEndTime: configEndTime,
    configTimeInterval,
    configWeekdays: weekdays,
    configVehicleClasses,
    authorInstitution,
    authorLogoKey,
    authorEmail,
    authorCity,
    authorPostalCode,
    authorCountry,
    authorStreet,
    authorPhone,
  };
};

export { reportParametersToRequest };
