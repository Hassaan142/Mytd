import * as util from 'modules/measurements/util';
const { describe, it, expect } = global;

describe('filtersToString', () => {
  it('converts partial filters to string', () => {
    const given = {
      vehicleClasses: ['CAR', 'TRUCK'],
    };
    const expected = 'vehicleClasses=CAR%2CTRUCK';
    expect(util.filtersToString(given)).toEqual(expected);
  });

  it('converts partial filters to string (2)', () => {
    const given = {
      startDate: 'foo',
      vehicleClasses: [],
    };
    const expected = 'startDate=foo';
    expect(util.filtersToString(given)).toEqual(expected);
  });

  it('converts complete filters to string', () => {
    const given = {
      vehicleClasses: ['CAR', 'TRUCK'],
      startDate: 'start',
      endDate: 'end',
    };
    const result = util.filtersToString(given);
    expect(result).toContain('startDate=start');
    expect(result).toContain('endDate=end');
    expect(result).toContain('vehicleClasses=CAR%2CTRUCK');
  });
});

describe('stringToFilters', () => {
  it('converts string to filters', () => {
    const given = 'end=2000&start=1000&vehicleClasses=CAR%2CTRUCK';
    const result = util.stringToFilters(given);
    expect(result.vehicleClasses).toContain('CAR');
    expect(result.vehicleClasses).toContain('TRUCK');
    expect(result.start).toEqual('1000');
    expect(result.end).toEqual('2000');
  });

  it('converts partial string to filters', () => {
    const given = 'end=2000';
    const result = util.stringToFilters(given);
    expect(result.end).toEqual('2000');
  });
});

describe('sampleIsEmpty', () => {
  it('detects empty sample (payload null) if no vehicle class is given', () => {
    const given = [12345, null];
    const expected = true;
    expect(util.sampleIsEmpty(given)).toEqual(expected);
  });

  it('detects empty sample (payload null) if vehicle class is given', () => {
    const given = [12345, null];
    const expected = true;
    expect(util.sampleIsEmpty(given, 'CAR')).toEqual(expected);
  });

  it('detects empty sample (value 0) if vehicle class is given', () => {
    const given = [12345, { CAR: { amount: 0 } }];
    const expected = true;
    expect(util.sampleIsEmpty(given, 'CAR')).toEqual(expected);
  });

  it('detects non-empty sample if vehicle class is given', () => {
    const given = [12345, { CAR: { amount: 10 } }];
    const expected = false;
    expect(util.sampleIsEmpty(given, 'CAR')).toEqual(expected);
  });

  it('detects empty sample (value 0) if vehicle class is given, but key nonexisting in data', () => {
    const given = [12345, {}];
    const expected = true;
    expect(util.sampleIsEmpty(given, 'CAR')).toEqual(expected);
  });
});

describe('getSampleGapTimes', () => {
  it('gathers gap times if no vehicle class given', () => {
    const given = [
      ['2018-08-01T10:00:00Z', null],
      ['2018-08-01T10:15:00Z', {}],
      ['2018-08-01T10:30:00Z', {}],
      ['2018-08-01T10:45:00Z', null],
      ['2018-08-01T11:00:00Z', null],
      ['2018-08-01T11:15:00Z', {}],
      ['2018-08-01T11:30:00Z', null],
    ];
    const expected = [
      [new Date('2018-08-01T10:00:00Z').getTime(), new Date('2018-08-01T10:15:00Z').getTime()],
      [new Date('2018-08-01T10:30:00Z').getTime(), new Date('2018-08-01T11:15:00Z').getTime()],
      [new Date('2018-08-01T11:15:00Z').getTime(), new Date('2018-08-01T11:30:00Z').getTime()],
    ];
    expect(util.getSampleGapTimes(given)).toEqual(expected);
  });

  it('gathers gap times if vehicle class given', () => {
    const given = [
      ['2018-08-01T10:00:00Z', null],
      ['2018-08-01T10:15:00Z', { CAR: { amount: 0 } }],
      ['2018-08-01T10:30:00Z', {}],
      ['2018-08-01T10:45:00Z', {}],
      ['2018-08-01T11:00:00Z', null],
      ['2018-08-01T11:15:00Z', { CAR: { amount: 10 } }],
      ['2018-08-01T11:30:00Z', null],
      ['2018-08-01T11:45:00Z', {}],
      ['2018-08-01T12:00:00Z', { TRUCK: { amount: 0 } }],
      ['2018-08-01T12:15:00Z', null],
    ];
    const expected = [
      [new Date('2018-08-01T10:00:00Z').getTime(), new Date('2018-08-01T11:15:00Z').getTime()],
      [new Date('2018-08-01T11:15:00Z').getTime(), new Date('2018-08-01T12:15:00Z').getTime()],
    ];
    expect(util.getSampleGapTimes(given, 'CAR')).toEqual(expected);
  });
});
