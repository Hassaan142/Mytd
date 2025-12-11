//@flow
import React from 'react';
import get from 'lodash/get';
import { useTranslators } from 'lib/lioness';
import Highcharts from 'highcharts';
import LoadingSpinner from 'modules/app/components/LoadingSpinner';

import {
  HighchartsProvider,
  HighchartsChart,
  Chart,
  XAxis,
  YAxis,
  Tooltip,
  SplineSeries,
  Title,
} from 'react-jsx-highcharts';

import type { MeasurementData, VehicleClass } from 'modules/measurements/typedefs';
import type { Selection } from 'lib/comms_v2/typeDefs';

type Props = {
  isLoading: boolean,
  title: string,
  colors: [number, number],
  data1: Selection<MeasurementData>,
  data2: Selection<MeasurementData>,
  vehicleClass?: VehicleClass,
};

const prepareMeasurementData = (data: MeasurementData, vc?: VehicleClass) =>
  data.samples.map(sample => [
    new Date(sample[0]).getTime(),
    vc ? get(sample[1], `${vc}.amount`, 0) : sample[1] ? sample[1].amount : 0,
  ]);

const ComparisonChart = (props: Props) => {
  const { isLoading, vehicleClass, colors, title, data1, data2 } = props;
  const { t } = useTranslators();
  if (isLoading) {
    return <LoadingSpinner />;
  }

  return (
    <HighchartsProvider Highcharts={Highcharts}>
      <HighchartsChart
        style={{ height: 350, display: 'block' }}
        plotOptions={{
          spline: {
            marker: {
              enabled: false,
            },
          },
        }}
      >
        <Chart />

        <Tooltip headerFormat="" />
        <Title>{title}</Title>
        <XAxis type="datetime">
          <XAxis.Title>{t('Time')}</XAxis.Title>
        </XAxis>

        <YAxis id="amount">
          <YAxis.Title>{t('Amount')}</YAxis.Title>
          <SplineSeries
            id="s1"
            name={`${t('Measurement')} 1`}
            data={prepareMeasurementData(data1, vehicleClass)}
            color={colors[0]}
          />
          <SplineSeries
            id="s2"
            name={`${t('Measurement')} 2`}
            data={prepareMeasurementData(data2, vehicleClass)}
            color={colors[1]}
          />
        </YAxis>
      </HighchartsChart>
    </HighchartsProvider>
  );
};

export default ComparisonChart;
