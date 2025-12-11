//@flow
import React, { memo, useState } from 'react';
import { useTranslators } from 'lib/lioness';
import { mergeWith, get } from 'lodash';
import Highcharts from 'highcharts';
import { HighchartsProvider, Chart, HighchartsChart, PieSeries, Title } from 'react-jsx-highcharts';
import LoadingSpinner from 'modules/app/components/LoadingSpinner';
import { VEHICLE_CLASSES_COLORS } from 'lib/constants';

import type { MeasurementDataGetFilters, MeasurementData } from 'modules/measurements/typedefs';
import type { Configuration } from 'modules/auth/typedefs';

type Props = {
  filters: MeasurementDataGetFilters,
  measurementData: MeasurementData,
  configuration: Configuration,
  isLoadingMeasurementData: boolean,
  vehicleClassNames: [string, string],
  vehicleClasses: Array<string>,
  title: string,
};

const VehicleDistributionChart = (props: Props) => {
  const { measurementData, isLoadingMeasurementData, vehicleClasses, vehicleClassNames, title } =
    props;
  const { t } = useTranslators();
  const [rendered, setRendered] = useState(false);

  if (isLoadingMeasurementData) {
    return <LoadingSpinner height="350px" />;
  }
  const measurementDataBlocks = [
    get(measurementData, 'vehicles.total', {}),
    get(measurementData, 'bicycles.total', {}),
    get(measurementData, 'pedestrians.total', {}),
  ];

  const totals = mergeWith(
    {},
    ...measurementDataBlocks,
    (totalsValue, measurementDataValue) => (totalsValue || 0) + measurementDataValue
  );

  const data = vehicleClasses
    .filter((vc) => !!vehicleClassNames[vc])
    .reduce((acc, vc, index) => {
      if (!totals) {
        return [];
      }
      const color = VEHICLE_CLASSES_COLORS[vc];
      const label = `${vehicleClassNames[vc]}: ${((100 / totals.amount) * totals[vc]).toFixed(
        1
      )} %`;
      return [
        ...acc,
        {
          y: totals[vc],
          name: label,
          color: color,
          dataLabels: {
            distance: 10,
          },
        },
      ];
    }, []);

  const other = totals.amount - data.reduce((acc, dp) => acc + dp.y, 0);
  if (other > 0) {
    data.push({
      y: other,
      name: t('Other') + `: ${((100 / totals.amount) * other).toFixed(1)} %`,
      color: 'silver',
      dataLabels: {
        distance: 10,
      },
    });
  }

  const isLoading = !rendered;

  return (
    <div style={{ height: '100%', display: 'flex', alignItems: 'center' }}>
      {isLoading && <LoadingSpinner height="350px" />}
      <HighchartsProvider Highcharts={Highcharts}>
        <HighchartsChart
          callback={setRendered}
          style={{ display: isLoading ? 'none' : 'block' }}
          plotOptions={{
            pie: {
              stickyTracking: true,
            },
          }}
        >
          <Chart />
          <Title>{title}</Title>
          <PieSeries id="vehicleClassDistribution" data={data} size="60%" innerSize="70%" />
        </HighchartsChart>
      </HighchartsProvider>
    </div>
  );
};

export default memo(VehicleDistributionChart);
