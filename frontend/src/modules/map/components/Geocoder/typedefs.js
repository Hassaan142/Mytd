//@flow
import type { Coordinates } from 'modules/map/typedefs';

export type AddressLatLng = {
  latLng: Coordinates,
  address: string,
};

export type DropdownValue = {
  key: string,
  text: string,
  value: string,
};

export interface ISearchProvider {
  performSearch(string): Promise<any>;
  normalizeResult(*): DropdownValue;
}
