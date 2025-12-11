//@flow
import qs from 'qs';
import pickBy from 'lodash/pickBy';
import { dateToUtc, utcToDate } from 'i18n/util';
import type { Coordinates } from 'modules/map/typedefs';
import type { Address } from 'modules/auth/typedefs';
import type { Measurement, MeasuringSite } from 'modules/measurements/typedefs';
import type { MapFilters, ForeignCoordinates, ArrayCoordinates } from 'modules/map/typedefs';

const convertToCoordinates = (coordinates: ForeignCoordinates): Coordinates => {
  let array = [];
  if (typeof coordinates === 'string') {
    array = [...coordinates.split(',').map((s) => s.trim())];
  } else if (Array.isArray(coordinates)) {
    array = coordinates;
  } else if (coordinates.lon) {
    array = [coordinates.lat, coordinates.lon];
  } else if (coordinates.lng) {
    array = [coordinates.lat, coordinates.lng];
  }
  const prepared = array.map((item) => parseFloat(item));

  if (prepared.length !== 2 || prepared.some((item) => Number.isNaN(item))) {
    throw new Error(
      `Could not convert to Coordinates: coordinates "${String(coordinates)}" has invalid format`
    );
  }
  return {
    latitude: prepared[0],
    longitude: prepared[1],
  };
};

const coordinatesToString = (coordinates: Coordinates): string =>
  `${coordinates.latitude},${coordinates.longitude}`;

const coordinatesToArrayCoordinates = (coordinates: Coordinates): ArrayCoordinates => [
  coordinates.latitude,
  coordinates.longitude,
];

const filtersToString = (filters: MapFilters): string => {
  const prepared = {
    ...filters,
    markedMeasurements: filters.markedMeasurements
      ? filters.markedMeasurements.join(',')
      : undefined,
    latLng: filters.latLng ? coordinatesToString(filters.latLng) : undefined,
    from: filters.from ? dateToUtc(filters.from) : undefined,
    to: filters.to ? dateToUtc(filters.to) : undefined,
  };

  return qs.stringify(prepared, { indices: false });
};

const stringToFilters = (filters: string): MapFilters => {
  const prepared = qs.parse(filters, { ignoreQueryPrefix: true });

  const { address, measuringSite, zoom, markedMeasurements } = prepared;
  const result = pickBy(
    {
      address,
      markedMeasurements: markedMeasurements
        ? markedMeasurements
            .split(',')
            .map((s) => s.trim())
            .map((s) => parseInt(s, 10))
        : undefined,
      measuringSite: measuringSite ? parseInt(measuringSite, 10) : undefined,
      zoom: zoom ? parseInt(zoom, 10) : undefined,
      latLng: prepared.latLng ? convertToCoordinates(prepared.latLng) : undefined,
      from: prepared.from ? utcToDate(prepared.from) : undefined,
      to: prepared.to ? utcToDate(prepared.to) : undefined,
    },
    (v) => v !== undefined
  );
  return result;
};

const coordinatesReadable = (coordinates: Coordinates): string => {
  return `${Math.abs(coordinates.latitude)}°${coordinates.latitude < 0 ? 'S' : 'N'}, ${Math.abs(
    coordinates.longitude
  )}°${coordinates.longitude < 0 ? 'W' : 'E'}`;
};

const addressReadable = (address: Address) => {
  return ['street', 'postalCode', 'city', 'region', 'countryCode']
    .map((prop) => address[prop])
    .join(' ');
};

const getMeasuringSiteForMeasurementId = (
  measurementId: number,
  measurements: Measurement[],
  measuringSites: MeasuringSite[]
) => {
  const measurement = measurements.find((m) => m.id === measurementId);
  return measuringSites.find((s) => s.url === (measurement || {}).measuringSite);
};

const measurementWithinDateRange = (measurement: Measurement, from: Date, to: Date): boolean => {
  const measurementStart = utcToDate(measurement.dataStart);
  return measurementStart >= from && measurementStart <= to;
};

const filterMeasurements = (
  measurements: Measurement[],
  measuringSites: MeasuringSite[],
  filters: MapFilters
) => {
  const { measuringSite, from, to } = filters;
  return measurements
    .filter(
      (measurement) =>
        !measuringSite ||
        measurement.measuringSite ===
          (measuringSites.find((site) => site.id === parseInt(measuringSite, 10)) || {}).url
    )
    .filter((measurement) => !from || !to || measurementWithinDateRange(measurement, from, to));
};

const getIconTypeForMeasuringSite = (site: MeasuringSite) => {
  return `${site.instrumentTypes.length ? site.instrumentTypes[0] : 'argos'}${
    site.amountMeasurements ? '' : 'Empty'
  }`;
};

const getMaxBounds = () => {
  const southWest = L.latLng(-85, -180);
  const northEast = L.latLng(85, 180);
  return L.latLngBounds(southWest, northEast);
};

export {
  filtersToString,
  stringToFilters,
  convertToCoordinates,
  coordinatesToArrayCoordinates,
  coordinatesToString,
  coordinatesReadable,
  addressReadable,
  getMeasuringSiteForMeasurementId,
  measurementWithinDateRange,
  filterMeasurements,
  getIconTypeForMeasuringSite,
  getMaxBounds,
};
