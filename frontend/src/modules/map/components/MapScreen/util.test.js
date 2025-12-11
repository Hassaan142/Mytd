//@flow
import { getMapPropsFromBrowserLocation } from './util';
const { describe, it, expect } = global;

describe('getMapPropsFromBrowserLocation', () => {
  it('gets map props via browser location', () => {
    const given = [{}, { latitude: 50, longitude: 50 }];

    expect(getMapPropsFromBrowserLocation(...given)).toEqual({
      bounds: { _northEast: { lat: 50, lng: 50 }, _southWest: { lat: 50, lng: 50 } },
      boundsOptions: { padding: [50, 50] },
      zoom: 12,
    });
  });
});
