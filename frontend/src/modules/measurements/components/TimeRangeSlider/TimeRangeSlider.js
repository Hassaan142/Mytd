import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { getNextHour, setDateToHours, utcToDate } from 'i18n/util';
import HighchartsReact from 'highcharts-react-official';
import Highcharts from 'highcharts/highstock';
import _ from 'lodash';

// [ISO date string, { amount: count }]
export type SeriesDataEntry = [string, { amount: number }];

type Props = {
  dataStart: string,
  dataEnd: string,
  width: number,
  chartHeader: string,
  initialMin: number,
  initialMax: number,
  minRange: number,
  maxRange: number,
  onDragEnd: (min: number, max: number) => void,
  dataSeriesName: string,
  dataSeries: SeriesDataEntry[],
  disabled: boolean,
};

const TimeRangeSlider = (props: Props) => {
  const {
    dataStart,
    dataEnd,
    width,
    chartHeader,
    initialMin,
    initialMax,
    minRange,
    maxRange,
    onDragEnd,
    dataSeries,
    dataSeriesName,
    disabled,
  } = props;
  const [navigatorRangeInitialized, setNavigatorRangeInitialized] = useState(false);
  const [navigatorSeries, setNavigatorSeries] = useState([]);
  const [bounds, setBounds] = useState({
    data: [],
    navigator: [],
  });
  const animationSpeed = 400;
  const updateTimeoutRef = useRef(null);

  // Set bounds once only
  useEffect(() => {
    if (bounds.data.length || !dataStart) return;
    const start = utcToDate(dataStart);
    const end = utcToDate(dataEnd);
    const xAxisLimitStart = setDateToHours(_.cloneDeep(start), start.getUTCHours());
    let yAxisLimitEnd: Date;

    yAxisLimitEnd = setDateToHours(_.cloneDeep(end), getNextHour(end));
    setBounds({ data: [start, end], navigator: [xAxisLimitStart, yAxisLimitEnd] });
  }, [bounds.data.length, dataEnd, dataStart]);

  // Update navigator series to a lot proper tick marks
  useEffect(() => {
    if (!dataSeries?.length) return;
    const data = dataSeries.map(([dateString, amountData]) => [
      new Date(dateString).getTime(),
      _.get(amountData, 'amount', 0),
    ]);
    setNavigatorSeries(data);
  }, [dataSeries]);

  const navigatorXAxisLabelFormatter = useCallback(function () {
    const date = new Date(this.value);
    if (date.getHours() === 0)
      return `<p style="font-size: 11px; font-weight: 800">
${date.getDate()} ${date.toLocaleString('default', { month: 'long' })}
</p>`;
    return `<p>${date.getHours()}:00</p>`;
  }, []);
  const chartXAxisLabelFormatter = useCallback(function () {
    const date = new Date(this.value);
    if (!date.getHours() && !date.getMinutes() && !date.getSeconds() && !date.getMilliseconds())
      return `<p style="font-size: 11px; font-weight: 800">
${date.getDate()} ${date.toLocaleString('default', { month: 'long' })}
</p>`;
    const minutes = date.getMinutes();
    const minutesString = minutes === 0 ? '00' : minutes.toString();
    return `<p>${date.getHours()}:${minutesString}</p>`;
  }, []);

  const handleDragEnd = (min: number, max: number) => onDragEnd(min, max);

  const chartOptions = useMemo(
    (): Highcharts.Options => ({
      accessibility: { enabled: false },
      chart: {
        height: disabled ? 1 : 240,
        width: width,
        animation: {
          duration: animationSpeed,
        },
      },
      yAxis: [{ visible: true, height: '100%' }],
      title: {
        text: chartHeader,
        style: { fontSize: 16, ...(!disabled ? { color: '#7c7c7c' } : {}) },
      },
      rangeSelector: { enabled: false },
      scrollbar: { enabled: !disabled },
      navigator: {
        enabled: !disabled,
        xAxis: { labels: { formatter: navigatorXAxisLabelFormatter } },
      },
      xAxis: [
        {
          visible: !disabled,
          min: bounds.data[0]?.getTime(),
          max: bounds.data[1]?.getTime(),
          minRange: minRange,
          maxRange: maxRange,
          events: {
            afterSetExtremes: function (e) {
              updateTimeoutRef.current && clearTimeout(updateTimeoutRef.current);
              const navigator = this.chart?.navigator;
              const scrollbar = navigator?.scrollbar;

              if (!navigatorRangeInitialized) {
                if (initialMin && initialMax) {
                  const newRange = [initialMin, initialMax];
                  this.setExtremes(newRange[0], newRange[1], true);
                  setNavigatorRangeInitialized(true);
                }
                return;
              }

              if (
                !disabled &&
                ((navigator && navigator.hasDragged) || (scrollbar && scrollbar.hasDragged))
              ) {
                // The handles are being dragged, if the user doesn't make any move, refresh the page, otherwise we can cancel it
                updateTimeoutRef.current = setTimeout(() => handleDragEnd(e.min, e.max), 1000);
              } else {
                // Allow the animation to complete
                setTimeout(() => handleDragEnd(e.min, e.max), animationSpeed + 100);
              }
            },
          },
          labels: { formatter: chartXAxisLabelFormatter },
        },
      ],
      series: [{ name: dataSeriesName, data: navigatorSeries }],
      time: { useUTC: false },
    }),
    // TODO: eslint-disable-next-line react-hooks/exhaustive-deps
    [
      bounds.data,
      disabled,
      dataSeriesName,
      chartHeader,
      initialMax,
      initialMin,
      navigatorSeries,
      width,
      onDragEnd,
      // navigatorRangeInitialized,
      // chartXAxisLabelFormatter,
      // navigatorXAxisLabelFormatter,
    ]
  );
  return (
    <HighchartsReact
      highcharts={Highcharts}
      constructorType={'stockChart'}
      options={chartOptions}
    />
  );
};

export default TimeRangeSlider;
