// @flow
import React, { Fragment } from 'react';

import DatePicker from 'modules/app/components/DatePicker';
import TimePicker from 'modules/app/components/TimePicker';

import type { Locale } from 'typedefs';

type Props = {
  t: Function,
  locale: Locale,
  tz?: string,
  onChangeDate?: (Date) => void,
  onChangeTime?: (string) => void,
  onChange?: (Date) => void,
  value: Date | String,
  enforceUTC?: boolean,
  minDate: Date,
  maxDate: Date,
  roundingMethod?: string,
  timeInterval?: number,
};

const combineDate = (date, time) => {
  if (!(date instanceof Date)) {
    throw new Error('The first argument must be a Date object.');
  }
  if (typeof time !== 'string') {
    throw new Error('The second argument must be a time string.');
  }

  const newDate = new Date(date.getTime());
  const [hours, minutes] = time.split(':').map(Number);
  newDate.setHours(hours, minutes);
  return newDate;
};

const alignDateToInterval = (dateValue, interval, roundingMethod = 'ceil') => {
  const minutes = dateValue.getMinutes();
  const roundingFunction = roundingMethod === 'ceil' ? Math.ceil : Math.floor;

  const roundedMinutes = roundingFunction(minutes / interval) * interval;

  return new Date(
    dateValue.getFullYear(),
    dateValue.getMonth(),
    dateValue.getDate(),
    dateValue.getHours(),
    roundedMinutes,
    0,
    0
  );
};

const DateTimePicker = (props: Props) => {
  const {
    t,
    locale,
    tz,
    onChangeDate,
    onChangeTime,
    onChange,
    value,
    minDate,
    maxDate,
    enforceUTC,
    timeInterval = 30,
    timeIntervalRoundingMethod = 'ceil',
  } = props;
  const dateValue = typeof value === 'string' ? (value === '' ? '' : new Date(value)) : value;
  const dateValueAligned = alignDateToInterval(dateValue, timeInterval, timeIntervalRoundingMethod);

  const defaultTime = dateValueAligned.toLocaleString('de', {
    timeZone: enforceUTC ? 'UTC' : tz,
    hour: 'numeric',
    minute: 'numeric',
  });

  const minDateAligned = minDate && alignDateToInterval(minDate, timeInterval, 'floor');
  const minDateHour =
    minDateAligned && (enforceUTC ? minDateAligned.getUTCHours() : minDateAligned.getHours());
  const minDateMinute =
    minDateAligned && (enforceUTC ? minDateAligned.getUTCMinutes() : minDateAligned.getMinutes());
  const minHours =
    minDateAligned && dateValueAligned.toDateString() === minDateAligned.toDateString()
      ? minDateHour
      : 0;
  const minMinutes =
    minDateAligned && dateValueAligned.toDateString() === minDateAligned.toDateString()
      ? minDateMinute
      : 0;

  const maxDateAligned =
    maxDate && alignDateToInterval(maxDate, timeInterval, timeIntervalRoundingMethod);
  const maxDateHour =
    maxDateAligned && (enforceUTC ? maxDateAligned.getUTCHours() : maxDateAligned.getHours());
  const maxDateMinute =
    maxDateAligned && (enforceUTC ? maxDateAligned.getUTCMinutes() : maxDateAligned.getMinutes());
  const maxHours =
    maxDateAligned && dateValueAligned.toDateString() === maxDateAligned.toDateString()
      ? maxDateHour
      : 23;
  const maxMinutes =
    maxDateAligned && dateValueAligned.toDateString() === maxDateAligned.toDateString()
      ? maxDateMinute
      : 60 - timeInterval;

  const minMaxTimeProps = {
    ...(maxHours !== undefined ? { maxHours, maxMinutes } : {}),
    ...(minHours !== undefined ? { minHours, minMinutes } : {}),
  };

  return (
    <Fragment>
      <DatePicker
        t={t}
        locale={locale}
        tz={tz}
        onChange={(day: Date) => {
          if (typeof onChangeDate === 'function') {
            onChangeDate(day);
          }
          if (typeof onChange === 'function') {
            onChange(combineDate(day, defaultTime));
          }
        }}
        value={dateValueAligned}
        minDay={minDateAligned}
        maxDay={maxDateAligned}
      />
      <TimePicker
        t={t}
        style={{ marginLeft: 8 }}
        onChange={(time: string) => {
          if (typeof onChangeTime === 'function') {
            onChangeTime(time);
          }
          if (typeof onChange === 'function') {
            onChange(combineDate(dateValueAligned, time));
          }
        }}
        value={defaultTime}
        interval={timeInterval}
        {...minMaxTimeProps}
      />
    </Fragment>
  );
};

export default DateTimePicker;
