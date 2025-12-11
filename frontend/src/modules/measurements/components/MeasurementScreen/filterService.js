//@flow
import { useEffect, useRef } from 'react';
import omit from 'lodash/omit';
import type { VehicleClass, MeasurementDataGetFilters } from 'modules/measurements/typedefs';

class FilterService {
  filters: MeasurementDataGetFilters;
  callback: (MeasurementDataGetFilters) => void = () => {};

  constructor(filters?: MeasurementDataGetFilters, callback?: (MeasurementDataGetFilters) => void) {
    if (callback) {
      this.callback = callback;
    }

    !!filters && this.setValues(filters, [], false);
    return this;
  }

  getFilters = () => this.filters;

  setValues = (
    values: MeasurementDataGetFilters,
    omitProps: string[] = [],
    triggerCallback: boolean = true
  ) => {
    this.filters = omit({ ...this.filters, ...values }, ...omitProps);
    this.callback && triggerCallback && this.callback(this.filters);
    return this;
  };

  setVehicleClasses = (vehicleClasses: VehicleClass[]) => this.setValues({ vehicleClasses });
  removeVehicleClass = (vehicleClass: VehicleClass) => {
    const vehicleClasses = this.getFilters().vehicleClasses;
    this.setValues({
      vehicleClasses:
        vehicleClasses && vehicleClasses.length
          ? vehicleClasses.filter((vc) => vc !== vehicleClass)
          : undefined,
    });
    return this;
  };
}

export const useFilterService = (
  filters: MeasurementDataGetFilters,
  onSetFilters: (filters: MeasurementDataGetFilters) => void,
  triggerCallback: boolean = false
): FilterService => {
  // https://reactjs.org/docs/hooks-faq.html#how-to-create-expensive-objects-lazily
  const filterService: { current: null | FilterService } = useRef(null);
  if (filterService.current === null) {
    filterService.current = new FilterService(filters, onSetFilters);
  }
  useEffect(() => {
    triggerCallback && filterService.current.callback(filterService.current.filters);
  }, [filterService, triggerCallback]);
  return filterService.current;
};

export default FilterService;
