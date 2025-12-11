//@flow
import React, { Fragment, useRef } from 'react';
import { T, useTranslators } from 'lib/lioness';
import get from 'lodash/get';
import { Table } from 'semantic-ui-react';

import * as i18nUtil from 'i18n/util';
import LoadingSpinner from 'modules/app/components/LoadingSpinner';
import ProgressBar from 'modules/app/components/ProgressBar';
import {
  NON_VEHICLE_CLASSES,
  ObjectClasses,
  VEHICLE_CLASSES_READABLE,
  VEHICLE_GROUPS,
} from 'lib/constants';

import type {
  ArgosMeasurement,
  MeasurementDataGetFilters,
  Measurement,
  MeasurementData,
  MeasuringSite,
} from 'modules/measurements/typedefs';
import type { Configuration } from 'modules/auth/typedefs';
import SelectionDataTable from './SelectionDataTable';
import SpeedAnalysisTable from './SpeedAnalysisTable';

type Props = {
  filters: MeasurementDataGetFilters,
  measurement: Measurement | ArgosMeasurement,
  configuration?: Configuration,
  measurementData: MeasurementData,
  measuringSite: MeasuringSite,
  isLoadingMeasurementData: boolean,
  speedMetric?: string,
  vehicleClasses: string[],
};

const BaseData = (props: Props) => {
  const {
    filters,
    measurement,
    configuration,
    measurementData,
    isLoadingMeasurementData,
    speedMetric,
    vehicleClasses,
  } = props;
  const { locale, t } = useTranslators();

  // noinspection JSUnusedLocalSymbols
  const nTotalVehiclesAmount = Object.entries(get(measurementData, 'vehicles.total', {}))
    .filter(([key]) => (vehicleClasses || []).includes(key) && !NON_VEHICLE_CLASSES.includes(key))
    .map(([key, value]) => value)
    .reduce((sum, a) => sum + a, 0);

  // noinspection JSUnusedLocalSymbols
  const nTotalPedestriansAmount = Object.entries(get(measurementData, 'pedestrians.total', {}))
    .filter(([key]) => key === ObjectClasses.PEDESTRIAN)
    .map(([key, value]) => value)
    .reduce((sum, a) => sum + a, 0);

  // noinspection JSUnusedLocalSymbols
  const nTotalBicyclesAmount = Object.entries(get(measurementData, 'bicycles.total', {}))
    .filter(([key]) => key === ObjectClasses.BICYCLE)
    .map(([key, value]) => value)
    .reduce((sum, a) => sum + a, 0);

  const savedTotalAmount = useRef<number | null>(null);
  const totalAmount = nTotalVehiclesAmount + nTotalPedestriansAmount + nTotalBicyclesAmount;

  if (totalAmount !== null && totalAmount > 0 && savedTotalAmount.current === null) {
    savedTotalAmount.current = totalAmount;
  }

  if (isLoadingMeasurementData) {
    return <LoadingSpinner />;
  }

  const computePercentage = (part, total) =>
    ((parseFloat(part) / parseFloat(total)) * 100).toFixed(1);

  const [percentVehicle, percentBicycle, percentPedestrians] = [
    nTotalVehiclesAmount,
    nTotalBicyclesAmount,
    nTotalPedestriansAmount,
  ].map((amount) => computePercentage(amount, totalAmount));

  if (!nTotalVehiclesAmount && !nTotalPedestriansAmount && !nTotalBicyclesAmount)
    return (
      <h2>
        <T>No data</T>
      </h2>
    );

  const vehicleOptions = {
    ...(vehicleClasses || []).reduce(
      (acc, vc) => ({ ...acc, [vc]: t(VEHICLE_CLASSES_READABLE[vc]) }),
      {}
    ),
    ...Object.entries(configuration.vehicleGroups || {}).reduce(
      (acc, [id, vg]) => ({
        ...acc,
        [id]: vg.name,
      }),
      {}
    ),
  };
  // noinspection JSUnusedLocalSymbols
  return (
    <div>
      <Table>
        <Table.Body>
          <Table.Row>
            <Table.Cell>
              <T>Start date</T>
            </Table.Cell>
            <Table.Cell>
              {filters.start
                ? i18nUtil.formatDateReadable(new Date(filters.start), locale, true)
                : '---'}
            </Table.Cell>
          </Table.Row>
          <Table.Row>
            <Table.Cell>
              <T>End date</T>
            </Table.Cell>
            <Table.Cell>
              {filters.end
                ? i18nUtil.formatDateReadable(new Date(filters.end), locale, true)
                : '---'}
            </Table.Cell>
          </Table.Row>
        </Table.Body>
      </Table>
      <h3 style={{ marginLeft: 8 }}>
        <T>Objects Analysis</T>
      </h3>

      <SelectionDataTable
        title={t('Vehicles')}
        totalValue={nTotalVehiclesAmount}
        percent={percentVehicle}
      >
        {Object.entries(vehicleOptions)
          .filter(
            ([vehicleClass, name]) =>
              Object.hasOwn(get(measurementData, 'vehicles.total', {}), vehicleClass) &&
              !NON_VEHICLE_CLASSES.includes(vehicleClass)
          )
          .map(([vehicleClass, name], index) => {
            // $FlowFixMe weird
            const total = measurementData.vehicles.total[vehicleClass];
            const percent =
              measurementData.vehicles.total.amount > 0
                ? VEHICLE_GROUPS.includes(vehicleClass)
                  ? ((100 / savedTotalAmount.current) * total).toFixed(1)
                  : ((100 / totalAmount) * total).toFixed(1)
                : 0;
            return (
              <Table.Row
                key={vehicleClass}
                style={
                  (filters.vehicleClasses || []).includes(vehicleClass) ? {} : { display: 'none' }
                }
              >
                <Table.Cell width={6}>{name}</Table.Cell>
                <Table.Cell width={10} style={{ minWidth: '40%' }}>
                  <ProgressBar percent={percent} label={`${percent} % (${total})`} />
                </Table.Cell>
              </Table.Row>
            );
          })}
      </SelectionDataTable>

      <SelectionDataTable
        title={t('Bicycles')}
        totalValue={nTotalBicyclesAmount}
        percent={percentBicycle}
      />

      {measurement.dataSets[0].polygonMode && (
        <SelectionDataTable
          title={t('Pedestrians')}
          totalValue={nTotalPedestriansAmount}
          percent={percentPedestrians}
        />
      )}

      {measurement.dataIsSpeedMeasured && measurement.directions.length === 2 && (
        <Fragment>
          <h3 style={{ marginLeft: 8 }}>
            <T>Speed Analysis</T>
          </h3>
          <SpeedAnalysisTable
            directionName1={measurement.directionNames[measurement.directions[0]]}
            directionName2={measurement.directionNames[measurement.directions[1]]}
            dataFromDirection1={get(measurementData.vehicles.edges, [
              measurement.directions[0],
              measurement.directions[1],
            ])}
            dataFromDirection2={get(measurementData.vehicles.edges, [
              measurement.directions[1],
              measurement.directions[0],
            ])}
            speedMetric={speedMetric}
            title={t('Vehicles')}
          />
          {!!nTotalBicyclesAmount && (
            <SpeedAnalysisTable
              directionName1={measurement.directionNames[measurement.directions[0]]}
              directionName2={measurement.directionNames[measurement.directions[1]]}
              dataFromDirection1={get(measurementData.bicycles.edges, [
                measurement.directions[0],
                measurement.directions[1],
              ])}
              dataFromDirection2={get(measurementData.bicycles.edges, [
                measurement.directions[1],
                measurement.directions[0],
              ])}
              speedMetric={speedMetric}
              title={t('Bicycles')}
            />
          )}
        </Fragment>
      )}
    </div>
  );
};

export default BaseData;
