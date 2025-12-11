//@flow
import padStart from 'lodash/padStart';
import languageConfig from 'i18n/languageConfig';
import type { Locale } from 'typedefs';

const months = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
];

const weekdays = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];

export const roundToLastQuarterHour = (date: Date): Date => {
  const mins = Math.floor(date.getUTCMinutes() / 15) * 15;
  date.setUTCMinutes(mins);
  date.setUTCSeconds(0);
  date.setUTCMilliseconds(0);
  return date;
};

export const roundToNextQuarterHour = (date: Date): Date => {
  const mins = Math.floor((date.getUTCMinutes() + 15) / 15) * 15;
  date.setUTCMinutes(mins);
  date.setUTCSeconds(0);
  date.setUTCMilliseconds(0);
  return date;
};

export const getMonths = (t: (string) => string) => months.map(t);
export const getWeekdays = (t: (string) => string) => weekdays.map(t);
export const dateToUtc = (date: Date): string => date.toJSON();
export const utcToDate = (utc: string): Date => new Date(utc);
export const dateToTime = (date: Date): string => {
  return `${padStart(date.getUTCHours().toString(), 2, '0')}:${padStart(
    date.getUTCMinutes().toString(),
    2,
    '0'
  )}:${padStart(date.getUTCSeconds().toString(), 2, '0')}`;
};
export const setDateToHours = (
  date: Date,
  hours: number = 0,
  minutes: number = 0,
  seconds: number = 0
) => {
  date.setUTCHours(hours);
  date.setUTCMinutes(minutes);
  date.setUTCSeconds(seconds);
  date.setUTCMilliseconds(0);
  return date;
};

export const formatDateReadable = (
  date: Date | string,
  locale: Locale,
  withTime?: boolean,
  timezone?: string,
  options?: Intl$DateTimeFormatOptions,
  formatConfigOverride: Object = {}
): string => {
  const obj = typeof date === 'string' ? utcToDate(date) : date;
  if (!obj) return '';

  const formatConfig = options || {
    year: 'numeric',
    month: 'long',
    day: '2-digit',
    timeZone: timezone,
    ...formatConfigOverride,
  };

  const localeExt = languageConfig.find((lang) => lang.languageCode === locale);

  return obj.toLocaleDateString(
    localeExt.locale,
    withTime
      ? {
          ...formatConfig,
          hour: 'numeric',
          minute: 'numeric',
          second: 'numeric',
        }
      : formatConfig
  );
};

export const getInterval = (value: number, unit: 'second' | 'minute' | 'hour') => {
  const oneSecond = 1000;
  const oneMinute = 60 * oneSecond;
  const oneHour = 60 * oneMinute;
  if (unit === 'second') return value * oneSecond;
  if (unit === 'minute') return value * oneMinute;
  if (unit === 'hour') return value * oneHour;
};

const _getClosest6HourQuadrantBeforeCurrentDate = (date: Date) => {
  const hours = date.getUTCHours() + 1;
  if (hours < 6) return 0;
  if (hours < 12) return 6;
  if (hours < 18) return 12;
  if (hours < 24) return 18;
};
const _getClosest6HourQuadrantAfterCurrentDate = (date: Date) => {
  const hours = date.getUTCHours() + 1;
  if (hours > 18) return 24;
  if (hours > 12) return 18;
  if (hours > 6) return 12;
  if (hours > 0) return 6;
};
export const getClosest6HourQuadrant = (date: Date, before: boolean) =>
  before
    ? _getClosest6HourQuadrantBeforeCurrentDate(date)
    : _getClosest6HourQuadrantAfterCurrentDate(date);

export const getNextHour = (date: Date) => {
  const updatedDate = new Date(date);
  updatedDate.setTime(updatedDate.getTime() + getInterval(1, 'hour'));
  return updatedDate.getUTCHours();
};
