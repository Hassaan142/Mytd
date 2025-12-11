//@flow
import React, { useState, useEffect, memo } from 'react';
import { useTranslators } from 'lib/lioness';
import Highcharts from 'highcharts';
import { Radio } from 'semantic-ui-react';
import {
  HighchartsProvider,
  HighchartsChart,
  Chart,
  XAxis,
  YAxis,
  SplineSeries,
  Title,
  Tooltip,
  PlotBand,
} from 'react-jsx-highcharts';
import has from 'lodash/has';

import * as util from 'modules/measurements/util';
import LoadingSpinner from 'modules/app/components/LoadingSpinner';
import type { Direction, MeasurementDataFieldsForObjectClass } from 'modules/measurements/typedefs';
import { formatDateReadable } from 'i18n/util';

type Props = {
  gapTimes: [number, number][],
  color: string,
  measurementData: MeasurementDataFieldsForObjectClass,
  isLoadingMeasurementData: boolean,
  from: Direction,
  to: Direction,
  fromName: string,
  toName: string,
  speedMetric: string,
  chartTitle: string,
};

const renderPlotBand = (band, index: number) => {
  const { from, to } = band;
  const id = `${from}-${to || ''}`;
  const color = index % 2 ? '#FFFFFF' : 'rgba(68, 170, 213, 0.1)';
  return (
    <PlotBand id={id} key={id} from={from} to={to} color={color}>
      <PlotBand.Label align="left" verticalAlign="top" y={-10}>
        {band.label}
      </PlotBand.Label>
    </PlotBand>
  );
};

const SpeedChart = (props: Props) => {
  const {
    color,
    measurementData,
    from,
    to,
    chartTitle,
    isLoadingMeasurementData,
    speedMetric,
  } = props;
  const { t, locale } = useTranslators();
  const [rendered, setRendered] = useState(false);
  const [v, setV] = useState('v85');

  useEffect(() => {
    Highcharts.setOptions({
      global: {
        timezoneOffset: new Date().getTimezoneOffset(),
      },
    });
  }, []);

  const getBand = () => {
    return {
      label: `${v}: ${measurementData.edges[from][to][v].toFixed(1) || ''} ${speedMetric}`,
      from: 0,
      to: measurementData.total[v],
    };
  };

  if (isLoadingMeasurementData) {
    return <LoadingSpinner height="350px" />;
  }

  const vAvg = util.getEdgesSeries(measurementData.samples, from, to, 'vavg');
  const vOther = util.getEdgesSeries(measurementData.samples, from, to, v);
  // const gapTimes = util.getSampleGapTimes(measurementData.samples);

  return (
    <div>
      {['vmin', 'vmax', 'vavg', 'v15', 'v50', 'v85']
        .filter(speedClass => has(measurementData.edges, `${from}.${to}.${speedClass}`))
        .map(speedClass => (
          <Radio
            key={speedClass}
            value={speedClass}
            checked={v === speedClass}
            name={`vClass-${from}-{to}`}
            label={`${speedClass}: ${measurementData.edges[from][to][speedClass].toFixed(
              1
            )} ${speedMetric}`}
            onChange={() => setV(speedClass)}
            style={{ marginRight: 10 }}
          />
        ))}
      {!rendered && <LoadingSpinner />}

      <HighchartsProvider Highcharts={Highcharts}>
        <HighchartsChart
          style={{ height: 350 }}
          callback={setRendered}
          plotOptions={{
            yAxis: {
              plotBands: {
                zIndex: 20,
              },
            },
            spline: {
              lineWidth: 2,
              states: {
                hover: {
                  lineWidth: 2,
                },
              },
              marker: {
                enabled: false,
              },
            },
          }}
        >
          <Chart />
          <Title>{chartTitle}</Title>
          <Tooltip
            formatter={function() {
              const formattedDateTimeStr = formatDateReadable(new Date(this.x), locale, true, '', {
                weekday: 'long',
                month: 'long',
                day: '2-digit',
              });
              const circle = '\u25CF';
              const circleColor = this.color;

              return `${formattedDateTimeStr}<br/><span style="color:${circleColor}">${circle}</span><b>${
                this.series.name
              }</b> ${this.y.toFixed(1)} ${speedMetric}`;
            }}
          />

          <XAxis type="datetime">
            <XAxis.Title>{t('Time')}</XAxis.Title>
            {/*{gapTimes.length > 0 &&*/}
            {/*  gapTimes.map((gapTime, index) => {*/}
            {/*    return (*/}
            {/*      <PlotBand*/}
            {/*        key={index}*/}
            {/*        id={`gap-${index}`}*/}
            {/*        from={gapTime[0]}*/}
            {/*        to={gapTime[1]}*/}
            {/*        color="rgba(0, 0, 0, 0.1)"*/}
            {/*        label={{ text: t('No data'), verticalAlign: 'middle' }}*/}
            {/*      />*/}
            {/*    );*/}
            {/*  })}*/}
          </XAxis>

          <YAxis id="speed">
            <YAxis.Title>{t('Speed')}</YAxis.Title>
            <SplineSeries id="speed-0" name={v} data={vOther} color={color} />
            <SplineSeries id="speed-1" name={t('Ø Speed')} data={vAvg} color={'#333'} />
            {has(measurementData.edges, `${from}.${to}.${v}`) && renderPlotBand(getBand(), 0)}
          </YAxis>
        </HighchartsChart>
      </HighchartsProvider>
    </div>
  );
};

export default memo(SpeedChart);
