//@flow
import * as mappers from 'modules/measurements/mappers';
const { describe, it, expect } = global;

describe('reportParametersToRequest', () => {
  it('creates correct report request', () => {
    const given = {
      authorStreet: 'somestreet',
      authorPostalCode: 'somepostal',
      authorCity: 'somecity',
      authorCountry: 'somecountry',
      authorEmail: 'someemail',
      authorPhone: 'somephone',
      authorInstitution: 'someinstitution',
      weekdays: ['WED', 'THU'],
      configVehicleClasses: ['CAR', 'TRUCK'],
      configStartDate: new Date('2018-08-01T00:00:00Z'),
      configStartTime: '10:00',
      configEndDate: new Date('2018-08-10T00:00:00Z'),
      configEndTime: '20:00',
    };

    const expected = {
      configStartDate: '2018-08-01T00:00:00.000Z',
      configEndDate: '2018-08-10T00:00:00.000Z',
      configStartTime: '10:00',
      configEndTime: '20:00',
      configWeekdays: ['WED', 'THU'],
      configVehicleClasses: ['CAR', 'TRUCK'],
      authorInstitution: 'someinstitution',
      authorEmail: 'someemail',
      authorCity: 'somecity',
      authorPostalCode: 'somepostal',
      authorCountry: 'somecountry',
      authorStreet: 'somestreet',
      authorPhone: 'somephone',
    };
    expect(mappers.reportParametersToRequest(given)).toEqual(expected);
  });
});

/* NO SUCH FUNCTION TO BE TESTED
describe('filtersToRequest', () => {
  it('creates correct measurement filter request', () => {
    const given = {
      vehicleClasses: ['CAR', 'TRUCK'],
      freq: 15,
      start: '2018-08-10T00:00:00Z',
      end: '2018-08-11T00:00:00Z',
    };

    const expected = {
      vehicle_classes: ['CAR', 'TRUCK'],
      freq: 15,
      start: '2018-08-10T00:00:00Z',
      end: '2018-08-11T00:00:00Z',
    };
    expect(mappers.filtersToRequest(given)).toEqual(expected);
  });
});
*/
