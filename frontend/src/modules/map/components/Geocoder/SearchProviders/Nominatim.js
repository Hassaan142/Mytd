//@flow
import BaseSearchProvider, { addressLatLngToString } from './Base';
import type { DropdownValue, ISearchProvider } from '../typedefs';

type Result = {
  display_name: string,
  place_id: string,
  lat: number,
  lon: number,
};

export default class Nominatim extends BaseSearchProvider implements ISearchProvider {
  normalizeResult = (result: Result): DropdownValue => ({
    key: result.place_id,
    text: result.display_name,
    value: addressLatLngToString({
      latLng: { latitude: result.lat, longitude: result.lon },
      address: result.display_name,
    }),
  });
}
