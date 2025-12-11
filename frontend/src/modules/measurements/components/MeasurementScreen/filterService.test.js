//@flow
import FilterService from './filterService';
const { describe, it, expect } = global;

const defaultFilters = {
  vehicleClasses: ['CAR', 'BICYCLE'],
  start: '2018-01-01T01:01:01+00:00',
  end: '2018-01-01T01:01:01+00:00',
};

describe('filterService', () => {
  it('returns filters', () => {
    const filters = { ...defaultFilters };
    const service = new FilterService(filters);
    expect(service.getFilters()).toEqual(filters);
  });

  it('sets values', () => {
    const filters = { ...defaultFilters };
    const service = new FilterService(filters);
    expect(service.setValues({ vehicleClasses: ['CAR'] }).getFilters()).toEqual({
      vehicleClasses: ['CAR'],
      start: '2018-01-01T01:01:01+00:00',
      end: '2018-01-01T01:01:01+00:00',
    });
  });

  it('omits values', () => {
    const filters = { ...defaultFilters };
    const service = new FilterService(filters);
    expect(service.setValues({ vehicleClasses: ['CAR'] }, ['end']).getFilters()).toEqual({
      vehicleClasses: ['CAR'],
      start: '2018-01-01T01:01:01+00:00',
    });
  });

  it('sets vehicleClasses', () => {
    const filters = { ...defaultFilters };
    const service = new FilterService(filters);
    expect(service.setVehicleClasses(['CAR', 'BUS']).getFilters()).toEqual({
      vehicleClasses: ['CAR', 'BUS'],
      start: '2018-01-01T01:01:01+00:00',
      end: '2018-01-01T01:01:01+00:00',
    });
  });

  it('removes vehicleClass', () => {
    const filters = { ...defaultFilters };
    const service = new FilterService(filters);
    expect(service.removeVehicleClass('CAR').getFilters()).toEqual({
      vehicleClasses: ['BICYCLE'],
      start: '2018-01-01T01:01:01+00:00',
      end: '2018-01-01T01:01:01+00:00',
    });
  });
});
