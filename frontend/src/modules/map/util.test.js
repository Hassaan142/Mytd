//@flow
import {
  convertToCoordinates,
  coordinatesToArrayCoordinates,
  coordinatesToString,
  filtersToString,
  stringToFilters,
  addressReadable,
  coordinatesReadable,
} from 'modules/map/util';
const { describe, it, expect } = global;

describe('convertToCoordinates', () => {
  it('converts valid string', () => {
    expect(convertToCoordinates('10,    30')).toEqual({
      latitude: 10,
      longitude: 30,
    });
  });

  it('does not convert string containing non-numeric bits', () => {
    expect(() => convertToCoordinates('10,    foo')).toThrow();
  });

  it('does not convert valid string', () => {
    expect(() => convertToCoordinates('10,30,40')).toThrow();
  });

  it('does convert valid LatLng', () => {
    expect(convertToCoordinates({ lat: 10.0, lng: 20.0 })).toEqual({
      latitude: 10.0,
      longitude: 20.0,
    });
  });

  it('does not convert LatLng if lat is missing', () => {
    //$FlowFixMe
    expect(() => convertToCoordinates({ lng: 20.0 })).toThrow();
  });

  it('does not convert LatLng if lng is missing', () => {
    //$FlowFixMe
    expect(() => convertToCoordinates({ lat: 20.0 })).toThrow();
  });

  it('does not convert LatLng contains non-numeric', () => {
    //$FlowFixMe
    expect(() => convertToCoordinates({ lat: 10.0, lng: 'foo' })).toThrow();
  });

  it('converts valid array of numbers', () => {
    expect(convertToCoordinates([10.0, 20.0])).toEqual({
      latitude: 10.0,
      longitude: 20.0,
    });
  });

  it('converts valid LatLon', () => {
    expect(convertToCoordinates({ lat: 10.0, lon: 20.0 })).toEqual({
      latitude: 10.0,
      longitude: 20.0,
    });
  });

  it('does not convert LatLon if lat is missing', () => {
    //$FlowFixMe
    expect(() => convertToCoordinates({ lon: 20.0 })).toThrow();
  });

  it('does not convert LatLng contains non-numeric', () => {
    // $FlowFixMe
    expect(() => convertToCoordinates({ lat: 10.0, lon: 'foo' })).toThrow();
  });

  it('converts valid array of numbers', () => {
    expect(convertToCoordinates([10.0, 20.0])).toEqual({
      latitude: 10.0,
      longitude: 20.0,
    });
  });

  it('does not convert valid array of numbers', () => {
    expect(convertToCoordinates([10.0, 20.0])).toEqual({
      latitude: 10.0,
      longitude: 20.0,
    });
  });

  it('converts invalid array of numbers', () => {
    //$FlowFixMe
    expect(() => convertToCoordinates(['foo', 20.0])).toThrow();
  });
});

describe('coordinatesToArrayCoordinates', () => {
  it('converts coordinates to array', () => {
    expect(coordinatesToArrayCoordinates({ latitude: 10, longitude: 20 })).toEqual([10, 20]);
  });
});

describe('coordinatesToString', () => {
  it('converts coordinates to string', () => {
    expect(coordinatesToString({ latitude: 10, longitude: 20 })).toEqual('10,20');
  });
});

describe('filtersToString', () => {
  it('converts partial filters to string', () => {
    const given = {
      address: 'Some address',
      measuringSite: 3,
      zoom: 3,
    };
    const expected = 'address=Some%20address&measuringSite=3&zoom=3';
    expect(filtersToString(given)).toEqual(expected);
  });

  it('converts complete filters to string', () => {
    const given = {
      address: 'Some address',
      measuringSite: 3,
      zoom: 3,
      latLng: { latitude: 10, longitude: 20 },
      from: new Date('2018-01-01T10:10:10Z'),
      to: new Date('2018-01-01T10:10:10Z'),
    };
    const result = filtersToString(given);

    expect(result).toContain('address=Some%20address');
    expect(result).toContain('from=2018-01-01T10%3A10%3A10.000Z');
    expect(result).toContain('latLng=10%2C20');
    expect(result).toContain('measuringSite=3');
    expect(result).toContain('to=2018-01-01T10%3A10%3A10.000Z');
    expect(result).toContain('zoom=3');
  });
});

describe('stringToFilters', () => {
  it('converts string to filters', () => {
    const given = 'address=Some%20address&measuringSite=3&zoom=3';
    const expected = {
      address: 'Some address',
      measuringSite: 3,
      zoom: 3,
    };
    expect(stringToFilters(given)).toEqual(expected);
  });

  it('converts partial string to filters', () => {
    const given = 'address=Some%20address';
    const expected = {
      address: 'Some address',
    };
    expect(stringToFilters(given)).toEqual(expected);
  });
});

describe('addressReadable', () => {
  it('makes an address readable', () => {
    const given = {
      street: 'Street',
      postalCode: '50000',
      city: 'Köln',
      region: 'NRW',
      countryCode: 'DE',
    };
    const expected = 'Street 50000 Köln NRW DE';
    expect(addressReadable(given)).toEqual(expected);
  });
});

describe('coordinatesReadable', () => {
  it('makes coordinates readable', () => {
    const given = {
      latitude: 20,
      longitude: 30,
    };
    const expected = '20°N, 30°E';
    expect(coordinatesReadable(given)).toEqual(expected);
  });

  it('makes coordinates readable for other earth side', () => {
    const given = {
      latitude: -20,
      longitude: -30,
    };
    const expected = '20°S, 30°W';
    expect(coordinatesReadable(given)).toEqual(expected);
  });
});
