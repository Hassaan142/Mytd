//@flow
import { useRef } from 'react';
import type { ISearchProvider, DropdownValue, AddressLatLng } from '../typedefs';

export const addressLatLngToString = (value: AddressLatLng): string =>
  `${value.latLng.latitude},${value.latLng.longitude}|${value.address}`;

export const stringToAddressLatLng = (value: string): AddressLatLng => {
  const bits = value.split('|');
  const [latlngStr, ...rest] = bits;
  const latlng = latlngStr.split(',').map(n => parseFloat(n));

  return {
    latLng: {
      latitude: latlng[0],
      longitude: latlng[1],
    },
    address: rest.join('|'),
  };
};

export default class BaseSearchProvider implements ISearchProvider {
  template: string = '';
  debug: boolean = false;

  constructor(template: string, debug: boolean) {
    this.template = template;
    this.debug = debug;
  }

  prepareQuery = (query: string): string => this.template.replace('{query}', query);

  removeDupes = (results: DropdownValue[]): DropdownValue[] => {
    this.logMessage('Removing dupes from', results);
    return results.reduce((acc, result) => {
      if (!acc.find(i => i.value === result.value)) {
        acc.push(result);
      }
      return acc;
    }, []);
  };

  normalizeResult = (_: *): DropdownValue => {
    throw new Error('Not implemented');
  };

  // eslint-disable-next-line
  logMessage = (...props: *) => this.debug && console.log('[Geocoder]', ...props);

  performSearch = (q: string): Promise<any> => {
    return new Promise((resolve, reject) => {
      const value = this.prepareQuery(q);
      this.logMessage('Performing search: ', value);
      fetch(value)
        .then(response => response.json())
        .then((results: Array<*>) => {
          if (!results) {
            this.logMessage('Error retrieving results');
            reject('Error retrieving results');
          }
          this.logMessage('Server returned:', results);
          const normalized = results ? this.removeDupes(results.map(this.normalizeResult)) : [];
          this.logMessage('Returning normalized data:', normalized);
          resolve(normalized);
        });
    });
  };
}

export const useSearchProvider = (
  searchProviderClass: BaseSearchProvider,
  template: string,
  debug: boolean,
  ...args: any
): BaseSearchProvider => {
  // https://reactjs.org/docs/hooks-faq.html#how-to-create-expensive-objects-lazily
  const searchProvider = useRef(null);
  if (searchProvider.current === null) {
    searchProvider.current = new searchProviderClass(template, debug, ...args);
  }
  return searchProvider.current;
};
