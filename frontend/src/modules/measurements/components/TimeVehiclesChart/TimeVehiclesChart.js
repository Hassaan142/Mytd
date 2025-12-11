//@flow
import React, { useState, useEffect, memo } from 'react';
import { useTranslators } from 'lib/lioness';
import Highcharts from 'highcharts';
import { Button, Icon, Popup } from 'semantic-ui-react';
import {
  HighchartsProvider,
  HighchartsChart,
  Chart,
  XAxis,
  YAxis,
  Tooltip,
  SplineSeries,
  PlotBand,
  Title,
} from 'react-jsx-highcharts';
import LoadingSpinner from 'modules/app/components/LoadingSpinner';
import { SmallerThanDesktop } from 'modules/app/components/MediaQuery';
import { VEHICLE_CLASSES_READABLE, VEHICLE_CLASSES_COLORS, ObjectClasses } from 'lib/constants';
import type {
  MeasurementDataGetFilters,
  MeasurementDataFieldsForObjectClass,
  SamplePayload,
  VehicleClass,
} from 'modules/measurements/typedefs';
import type { Configuration } from 'modules/auth/typedefs';
import { formatDateReadable } from 'i18n/util';

type Props = {
  vehicleClasses: string[],
  filters: MeasurementDataGetFilters,
  measurementData: MeasurementDataFieldsForObjectClass,
  configuration: Configuration,
  onChangeTimeInterval: (number, number) => void,
  onUnsetTimeInterval: Function,
  isLoadingMeasurementData: boolean,
  chartTitle: string,
  chartClass: ObjectClasses.MOTOR_VEHICLE | ObjectClasses.PEDESTRIAN | ObjectClasses.BICYCLE,
  chartHeight: number,
  showPopup: boolean,
};

const getSamplesForVehicleClass = (vehicleClass: VehicleClass, samples: SamplePayload[]) => {
  return samples.reduce((acc, sample) => {
    return [
      ...acc,
      [
        new Date(sample[0]).getTime(),
        !sample[1] || !Object.keys(sample[1]).includes(vehicleClass)
          ? 0
          : sample[1][vehicleClass].amount,
      ],
    ];
  }, []);
};

const TimeVehiclesChart = (props: Props) => {
  const {
    vehicleClasses,
    measurementData,
    configuration,
    filters,
    onChangeTimeInterval,
    onUnsetTimeInterval,
    isLoadingMeasurementData,
    chartTitle,
    showPopup = true,
    chartHeight,
  } = props;
  const { t, locale } = useTranslators();
  const [, setRendered] = useState(false);
  useEffect(() => {
    Highcharts.setOptions({
      lang: {
        resetZoom: t('Reset zoom'),
      },
      global: {
        useUTC: false,
      },
    });
  }, [t]);

  if (isLoadingMeasurementData) {
    return <LoadingSpinner />;
  }

  let vehicleOptions = {
    ...vehicleClasses.reduce((acc, vc) => ({ ...acc, [vc]: t(VEHICLE_CLASSES_READABLE[vc]) }), {}),
    ...Object.entries(configuration.vehicleGroups || {}).reduce(
      (acc, [id, vg]) => ({
        ...acc,
        [id]: vg.name,
      }),
      {}
    ),
  };

  return (
    <div>
      <SmallerThanDesktop>
        {showPopup && (
          <Popup
            trigger={<Icon name="help" circular />}
            content={t('Pinch to zoom. Use two fingers to move viewport')}
            inverted
          />
        )}
      </SmallerThanDesktop>
      {!!filters.start && (
        <Button onClick={onUnsetTimeInterval}>{t('Unset time selection')}</Button>
      )}
      <HighchartsProvider Highcharts={Highcharts}>
        <HighchartsChart
          style={{ height: 350, display: isLoadingMeasurementData ? 'none' : 'block' }}
          callback={setRendered}
          plotOptions={{
            spline: {
              marker: {
                enabled: false,
              },
            },
          }}
        >
          <Chart
            height={chartHeight}
            zoomType="x"
            onSelection={(obj) => {
              const { xAxis } = obj;
              if (xAxis) {
                const min = new Date(xAxis[0].min).toISOString();
                const max = new Date(xAxis[0].max).toISOString();
                onChangeTimeInterval(min, max);
              } else {
                onUnsetTimeInterval();
              }
            }}
          />
          <Tooltip
            formatter={function () {
              const formattedDateTimeStr = formatDateReadable(new Date(this.x), locale, true, '', {
                weekday: 'long',
                month: 'long',
                day: '2-digit',
              });
              const circle = '\u25CF';
              const circleColor = this.color;

              return `${formattedDateTimeStr}<br/><span style="color:${circleColor}">${circle}</span>${
                this.series.name
              } <b>${Highcharts.numberFormat(this.y, 0)}</b>`;
            }}
          />

          <Title>{t(chartTitle)}</Title>
          <XAxis type="datetime">
            <XAxis.Title>{t('Time')}</XAxis.Title>
            {filters.start && filters.end && (
              <PlotBand
                id="selectedTimeInterval"
                from={filters.start}
                to={filters.end}
                color="rgba(68, 170, 213, 0.3)"
              />
            )}
          </XAxis>

          <YAxis id="amount">
            <YAxis.Title>{t('Amount')}</YAxis.Title>
            {Object.entries(vehicleOptions).map(([vehicleClass, name], index) => {
              const samples = getSamplesForVehicleClass(
                vehicleClass,
                measurementData.samples || []
              );
              return (
                <SplineSeries
                  key={index}
                  id={`vehicles-${vehicleClass}`}
                  name={name}
                  data={samples}
                  color={VEHICLE_CLASSES_COLORS[vehicleClass]}
                />
              );
            })}
          </YAxis>
        </HighchartsChart>
      </HighchartsProvider>
    </div>
  );
};

export default memo(TimeVehiclesChart);
