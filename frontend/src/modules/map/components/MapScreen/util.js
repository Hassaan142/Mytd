//@flow
import { latLngBounds } from 'leaflet';
import type { MapProps, Coordinates, MapFilters } from 'modules/map/typedefs';
import type { MeasuringSite } from 'modules/measurements/typedefs';
import { getMaxBounds } from '../../util';

const getBoundsMeasuringSite = (measuringSite: MeasuringSite) => [
  measuringSite.coordinates.latitude,
  measuringSite.coordinates.longitude,
];

const getBoundsMeasuringSites = (measuringSites: MeasuringSite[]) =>
  latLngBounds(measuringSites.map(getBoundsMeasuringSite));

export const getMapPropsFromUrl = (mapProps: MapProps, filters: MapFilters): MapProps => {
  return {
    ...mapProps,
    center:
      filters.latLng && filters.latLng.latitude && filters.latLng.longitude
        ? {
            lat: filters.latLng.latitude,
            lon: filters.latLng.longitude,
          }
        : undefined,
    zoom: filters.zoom ? parseInt(filters.zoom, 10) : 14,
  };
};

export const getMapPropsFromMeasurementSite = (
  mapProps: MapProps,
  measuringSite: MeasuringSite,
  zoom: number = 18
): MapProps => {
  const { latitude, longitude } = measuringSite.coordinates;
  return {
    ...mapProps,
    center: [latitude, longitude],
    zoom: zoom,
  };
};

export const getMapPropsFromMeasurementSites = (
  mapProps: MapProps,
  measuringSites: MeasuringSite[],
  zoom: number = 18
): MapProps =>
  measuringSites.length > 1
    ? {
        ...mapProps,
        bounds: getBoundsMeasuringSites(measuringSites),
        boundsOptions: { padding: [50, 50] },
      }
    : getMapPropsFromMeasurementSite(mapProps, measuringSites[0], zoom);

export const getMapPropsFromBrowserLocation = (
  mapProps: MapProps,
  browserLocation: Coordinates
): MapProps => {
  return {
    ...mapProps,
    zoom: 12,
    bounds: latLngBounds([[browserLocation.latitude, browserLocation.longitude]]),
    boundsOptions: { padding: [50, 50] },
  };
};

export const getMapProps = (
  measuringSites: MeasuringSite[],
  filters: MapFilters,
  browserLocation: Coordinates
): MapProps => {
  const mapProps = {
    center: [51.163375, 10.447683],
    zoom: 7,
    maxZoom: 19,
    minZoom: 2,
    maxBounds: getMaxBounds(),
    maxBoundsViscosity: 1.0,
  };

  // Case 1: LatLng given in URL
  const { latLng = {} } = filters;
  if (latLng.latitude && latLng.longitude) {
    return getMapPropsFromUrl(mapProps, filters);
  }

  // Case 2: A measuring site is selected
  if (filters.measuringSite) {
    const measuringSite: ?MeasuringSite =
      measuringSites &&
      measuringSites.find((site) => site.id === parseInt(filters.measuringSite, 10));
    return measuringSite ? getMapPropsFromMeasurementSite(mapProps, measuringSite) : mapProps;
  }

  // Case 3: There is more than 1 measurement site
  if ((measuringSites || []).length > 1) {
    return getMapPropsFromMeasurementSites(mapProps, measuringSites);
  }

  // Case 4: There is 1 measurement site
  if ((measuringSites || []).length === 1) {
    return getMapPropsFromMeasurementSite(mapProps, measuringSites[0]);
  }

  // Case 5: No measurement sites, center to customer HQ

  // Case 6: No customer data, center to browser geolocation
  if (browserLocation) {
    return browserLocation.latitude && browserLocation.longitude
      ? //$FlowFixMe
        getMapPropsFromBrowserLocation(mapProps, browserLocation)
      : mapProps;
  }

  // Case 7: Fallback case: Center of germany
  return mapProps;
};
