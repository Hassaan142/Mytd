//@flow
import { roundToLastQuarterHour, dateToUtc, utcToDate } from './util';
const { describe, it, expect } = global;

describe('roundToLastQuarterHour', () => {
  it('rounds date to last quarter hour when local date is current day', () => {
    const rounded = roundToLastQuarterHour(new Date('2018-01-01T10:23:02+01:00'));
    expect(rounded.getUTCDate()).toEqual(1);
    expect(rounded.getUTCMonth()).toEqual(0);
    expect(rounded.getUTCFullYear()).toEqual(2018);
    expect(rounded.getUTCHours()).toEqual(9);
    expect(rounded.getUTCMinutes()).toEqual(15);
    expect(rounded.getUTCSeconds()).toEqual(0);
    expect(rounded.getUTCMilliseconds()).toEqual(0);
  });

  it('rounds date to last half hour when local date is past day', () => {
    const rounded = roundToLastQuarterHour(new Date('2018-02-11T00:03:02+03:00'));
    expect(rounded.getUTCDate()).toEqual(10);
    expect(rounded.getUTCMonth()).toEqual(1);
    expect(rounded.getUTCFullYear()).toEqual(2018);
    expect(rounded.getUTCHours()).toEqual(21);
    expect(rounded.getUTCMinutes()).toEqual(0);
    expect(rounded.getUTCSeconds()).toEqual(0);
    expect(rounded.getUTCMilliseconds()).toEqual(0);
  });

  it('rounds date to last quarter hour after xx:15', () => {
    const rounded = roundToLastQuarterHour(new Date('2018-01-01T10:15:02+01:00'));
    expect(rounded.getUTCDate()).toEqual(1);
    expect(rounded.getUTCMonth()).toEqual(0);
    expect(rounded.getUTCFullYear()).toEqual(2018);
    expect(rounded.getUTCHours()).toEqual(9);
    expect(rounded.getUTCMinutes()).toEqual(15);
    expect(rounded.getUTCSeconds()).toEqual(0);
    expect(rounded.getUTCMilliseconds()).toEqual(0);
  });

  it('rounds date to last quarter hour after xx:30', () => {
    const rounded = roundToLastQuarterHour(new Date('2018-01-01T10:31:02+01:00'));
    expect(rounded.getUTCDate()).toEqual(1);
    expect(rounded.getUTCMonth()).toEqual(0);
    expect(rounded.getUTCFullYear()).toEqual(2018);
    expect(rounded.getUTCHours()).toEqual(9);
    expect(rounded.getUTCMinutes()).toEqual(30);
    expect(rounded.getUTCSeconds()).toEqual(0);
    expect(rounded.getUTCMilliseconds()).toEqual(0);
  });
  it('rounds date to last quarter hour after xx:45', () => {
    const rounded = roundToLastQuarterHour(new Date('2018-01-01T10:46:02+01:00'));
    expect(rounded.getUTCDate()).toEqual(1);
    expect(rounded.getUTCMonth()).toEqual(0);
    expect(rounded.getUTCFullYear()).toEqual(2018);
    expect(rounded.getUTCHours()).toEqual(9);
    expect(rounded.getUTCMinutes()).toEqual(45);
    expect(rounded.getUTCSeconds()).toEqual(0);
    expect(rounded.getUTCMilliseconds()).toEqual(0);
  });

  it('rounds date to last quarter hour after xx:00', () => {
    const rounded = roundToLastQuarterHour(new Date('2018-01-01T10:01:02+01:00'));
    expect(rounded.getUTCDate()).toEqual(1);
    expect(rounded.getUTCMonth()).toEqual(0);
    expect(rounded.getUTCFullYear()).toEqual(2018);
    expect(rounded.getUTCHours()).toEqual(9);
    expect(rounded.getUTCMinutes()).toEqual(0);
    expect(rounded.getUTCSeconds()).toEqual(0);
    expect(rounded.getUTCMilliseconds()).toEqual(0);
  });

  it('rounds date to last quarter hour on xx:00', () => {
    const rounded = roundToLastQuarterHour(new Date('2018-01-01T10:00:00+01:00'));
    expect(rounded.getUTCDate()).toEqual(1);
    expect(rounded.getUTCMonth()).toEqual(0);
    expect(rounded.getUTCFullYear()).toEqual(2018);
    expect(rounded.getUTCHours()).toEqual(9);
    expect(rounded.getUTCMinutes()).toEqual(0);
    expect(rounded.getUTCSeconds()).toEqual(0);
    expect(rounded.getUTCMilliseconds()).toEqual(0);
  });

  it('rounds date to last quarter hour on xx:15', () => {
    const rounded = roundToLastQuarterHour(new Date('2018-01-01T10:15:00+01:00'));
    expect(rounded.getUTCDate()).toEqual(1);
    expect(rounded.getUTCMonth()).toEqual(0);
    expect(rounded.getUTCFullYear()).toEqual(2018);
    expect(rounded.getUTCHours()).toEqual(9);
    expect(rounded.getUTCMinutes()).toEqual(15);
    expect(rounded.getUTCSeconds()).toEqual(0);
    expect(rounded.getUTCMilliseconds()).toEqual(0);
  });

  it('rounds date to last quarter hour on xx:30', () => {
    const rounded = roundToLastQuarterHour(new Date('2018-01-01T10:30:00+01:00'));
    expect(rounded.getUTCDate()).toEqual(1);
    expect(rounded.getUTCMonth()).toEqual(0);
    expect(rounded.getUTCFullYear()).toEqual(2018);
    expect(rounded.getUTCHours()).toEqual(9);
    expect(rounded.getUTCMinutes()).toEqual(30);
    expect(rounded.getUTCSeconds()).toEqual(0);
    expect(rounded.getUTCMilliseconds()).toEqual(0);
  });

  it('rounds date to last quarter hour on xx:45', () => {
    const rounded = roundToLastQuarterHour(new Date('2018-01-01T10:45:00+01:00'));
    expect(rounded.getUTCDate()).toEqual(1);
    expect(rounded.getUTCMonth()).toEqual(0);
    expect(rounded.getUTCFullYear()).toEqual(2018);
    expect(rounded.getUTCHours()).toEqual(9);
    expect(rounded.getUTCMinutes()).toEqual(45);
    expect(rounded.getUTCSeconds()).toEqual(0);
    expect(rounded.getUTCMilliseconds()).toEqual(0);
  });
});

describe('dateToUtc', () => {
  it('converts a date object to UTC date string when date contains TZ info', () => {
    const given = dateToUtc(new Date('2018-01-01T10:23:02+01:00'));
    const expected = '2018-01-01T09:23:02.000Z';
    expect(given).toEqual(expected);
  });
});

describe('utcToDate', () => {
  it('converts an UTC date string to UTC date string', () => {
    const given = utcToDate('2018-03-02T10:23:02+01:00');
    expect({
      year: given.getUTCFullYear(),
      month: given.getUTCMonth(),
      day: given.getUTCDate(),
      hour: given.getUTCHours(),
      minute: given.getUTCMinutes(),
      seconds: given.getUTCSeconds(),
    }).toEqual({
      year: 2018,
      month: 2,
      day: 2,
      hour: 9,
      minute: 23,
      seconds: 2,
    });
  });
});
