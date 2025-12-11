//@flow
/* =========================================================================
 * Coordinate types
 * ========================================================================= */
export type Coordinates = {|
  latitude: number,
  longitude: number,
|};

export type StringCoordinates = string;
export type LatLngCoordinates = {| lat: number, lng: number |};
export type LatLonCoordinates = {| lat: number, lon: number |};
export type ArrayCoordinates = [number, number];
export type ForeignCoordinates =
  | LatLngCoordinates
  | LatLonCoordinates
  | ArrayCoordinates
  | StringCoordinates;

/* =========================================================================
 * Map
 * ========================================================================= */
export type MapConfig = {|
  tileLayerUrl: string,
  attribution: string,
  geocoderQueryTemplate: string,
|};

export type MapProps = {
  zoom?: number,
  maxZoom?: number,
  minZoom?: number,
  center?: {
    lat: number,
    lon: number,
  },
  bounds?: {
    _northEast: Coordinates,
    _southWest: Coordinates,
  },
  maxBounds?: any,
  maxBoundsViscosity?: number,
  boundsOptions?: any,
};

export type MapFilters = {
  address?: string,
  latLng?: Coordinates,
  measuringSite?: number,
  zoom?: number,
  from?: Date,
  to?: Date,
  markedMeasurements?: number[],
};
