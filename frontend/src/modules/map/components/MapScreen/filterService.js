//@flow
import { useRef } from 'react';
import omit from 'lodash/omit';
import isEqual from 'lodash/isEqual';
import type { MapFilters } from 'modules/map/typedefs';
import type { AddressLatLng } from 'modules/map/components/Geocoder';

class FilterService {
  filters: MapFilters;
  callback: (MapFilters) => void = () => {};

  constructor(filters?: MapFilters, callback?: (MapFilters) => void) {
    filters && this.setValues(filters);
    if (callback) {
      this.callback = callback;
    }
    return this;
  }

  getFilters = () => this.filters;

  setValues = (values: MapFilters, omitProps: string[] = [], triggerCallback: boolean = true) => {
    this.filters = omit({ ...this.filters, ...values }, ...omitProps);
    this.callback && triggerCallback && this.callback(this.filters);
    return this;
  };

  addMarkedMeasurement = (measurement: number) =>
    this.setValues({
      markedMeasurements: [...(this.filters.markedMeasurements || []), measurement],
    });

  removeMarkedMeasurement = (measurement: number) =>
    this.setValues({
      markedMeasurements: [
        ...(this.filters.markedMeasurements || []).filter((m) => m !== measurement),
      ],
    });

  resetAllMeasurementMarkers = () => this.setValues({}, ['markedMeasurements']);

  setAddress = (value: AddressLatLng) => this.setValues({ ...value, zoom: 16 }, ['measuringSite']);

  selectMeasuringSite = (id?: number) => {
    return id
      ? this.setValues({ measuringSite: id }, ['address', 'latLng'])
      : this.setValues({}, ['latLng', 'zoom', 'measuringSite']);
  };

  setDateRange = (from?: Date, to?: Date) => {
    if (isEqual(from, this.filters.from) && isEqual(to, this.filters.to)) {
      return;
    }
    !!from && !!to ? this.setValues({ from, to }) : this.setValues({}, ['from', 'to']);
  };
}

export const useFilterService = (
  filters: MapFilters,
  onSetFilters: (filters: MapFilters) => void
): FilterService => {
  // https://reactjs.org/docs/hooks-faq.html#how-to-create-expensive-objects-lazily
  const filterService = useRef(null);
  if (filterService.current === null) {
    filterService.current = new FilterService(filters, onSetFilters);
  }
  return filterService.current;
};

export default FilterService;
