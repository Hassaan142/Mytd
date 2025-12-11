//@flow
import qs from 'qs';
import pickBy from 'lodash/pickBy';
import get from 'lodash/get';
import type {
  Direction,
  MeasurementDataGetFilters,
  SamplePayload,
  VehicleClass,
  VType,
} from 'modules/measurements/typedefs';
import { EdgeData } from 'modules/measurements/typedefs';

const filtersToString = (filters: MeasurementDataGetFilters): string => {
  const prepared = {
    ...filters,
    vehicleClasses: filters.vehicleClasses.length ? filters.vehicleClasses.join(',') : undefined,
  };

  return qs.stringify(prepared, { indices: false });
};

const stringToFilters = (filters: string): MeasurementDataGetFilters => {
  const { start, end, vehicleClasses, vehicleGroups } = qs.parse(filters, {
    ignoreQueryPrefix: true,
  });
  return pickBy(
    {
      start,
      end,
      vehicleClasses: vehicleClasses ? vehicleClasses.split(',').map((s) => s.trim()) : undefined,
      vehicleGroups: vehicleGroups ? vehicleGroups.split(',').map((s) => s.trim()) : undefined,
    },
    (v) => v !== undefined
  );
};

const sampleIsEmpty = (sample: SamplePayload, vehicleClass?: VehicleClass): boolean =>
  !sample[1] ||
  (!!vehicleClass && (!sample[1][vehicleClass] || sample[1][vehicleClass].amount === 0));

const getSampleGapTimes = (
  samples: SamplePayload[],
  vehicleClass?: VehicleClass
): [number, number][] => {
  const result = [];
  let currentStart = null;

  samples.forEach((sample, index) => {
    if (!currentStart && sampleIsEmpty(sample, vehicleClass)) {
      const gapStart = samples[Math.max(index - 1, 0)];
      currentStart = new Date(gapStart[0]).getTime();
      return;
    }
    if (currentStart && !sampleIsEmpty(sample, vehicleClass)) {
      const gapEnd = samples[Math.min(index, samples.length - 1)];
      result.push([currentStart, new Date(gapEnd[0]).getTime()]);
      currentStart = null;
      return;
    }
  });
  if (currentStart) {
    result.push([currentStart, new Date(samples[samples.length - 1][0]).getTime()]);
  }
  return result;
};

const getEdgesSeries = (
  samples: SamplePayload[],
  from: Direction,
  to: Direction,
  property: VType
): [number, number][] =>
  samples.map((sample) => [
    new Date(sample[0]).getTime(),
    get(sample[1], `edges.${from}.${to}.${property}`),
  ]);

export { filtersToString, stringToFilters, getEdgesSeries, getSampleGapTimes, sampleIsEmpty };
export const getEdgesForVehicleClasses = (vehicleClasses: VehicleClass[], edges: EdgeData) => {
  return (
    edges &&
    Object.keys(edges).reduce(
      (acc, origin) => ({
        ...acc,
        [origin]: Object.keys(edges[origin]).reduce(
          (destAcc, dest) => ({
            ...destAcc,
            [dest]: vehicleClasses
              .filter((vc) => Object.hasOwn(edges[origin][dest], vc))
              .reduce((total, vc) => total + edges[origin][dest][vc], 0),
          }),
          {}
        ),
      }),
      {}
    )
  );
};
