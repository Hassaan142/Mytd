//@flow
import type { ISearchProvider } from '../typedefs';

export default class GeocodingSearchProvider implements ISearchProvider {
  template: string = '';
  debug: boolean = false;

  constructor(template: string, debug: boolean) {
    this.template = template;
    this.debug = debug;
  }

  prepareQuery = (query: string): string => this.template.replace('{query}', query);

  normalizeResult = (address: *): any => {
    return {
      street: address.road,
      postalCode: address.postcode,
      city:
        address.city ||
        address.town ||
        address.village ||
        (address.suburb &&
          address.city_district &&
          `${address.suburb}, ${address.city_district}`) ||
        '',
      region: address.region || address.state,
      countryCode: address.country_code.toUpperCase(),
    };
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
          const normalized = results.length ? this.normalizeResult(results[0].address) : [];
          this.logMessage('Returning normalized data:', normalized);
          resolve(normalized);
        });
    });
  };
}
