import { getEdgeOffsets, getTotalIncoming, getTotalOutgoing } from './util';
const { describe, it, expect } = global;

describe('getEdgeOffset', () => {
  it('calculates offsets', () => {
    const given = {
      E: { S: 2, NW: 2 },
      S: { E: 2, NW: 2 },
    };
    const expected = {
      E: {
        out: {
          S: {
            offset: 0,
            width: 25,
            amount: 2,
          },
          NW: {
            offset: 25,
            width: 25,
            amount: 2,
          },
        },
        in: {
          NW: {
            offset: 0,
            width: 0,
            amount: null,
          },
          S: {
            offset: 0,
            width: 25,
            amount: 2,
          },
        },
      },
      S: {
        in: {
          E: {
            offset: 0,
            width: 25,
            amount: 2,
          },
          NW: {
            offset: 25,
            width: 0,
            amount: null,
          },
        },
        out: {
          NW: {
            offset: 0,
            width: 25,
            amount: 2,
          },
          E: {
            offset: 25,
            width: 25,
            amount: 2,
          },
        },
      },
      NW: {
        in: {
          S: {
            offset: 0,
            width: 25,
            amount: 2,
          },
          E: {
            offset: 25,
            width: 25,
            amount: 2,
          },
        },
        out: {
          E: {
            offset: 0,
            width: 0,
            amount: null,
          },
          S: {
            offset: 0,
            width: 0,
            amount: null,
          },
        },
      },
    };
    expect(getEdgeOffsets(given)).toEqual(expected);
  });
});

describe('getTotalIncoming', () => {
  it('gets total incoming amount for edge', () => {
    const given = {
      E: { S: 1000, NW: 2000 },
    };
    const expected = 3000;
    expect(getTotalIncoming('E', given)).toEqual(expected);
  });

  it('gets total incoming amount for edge, if source edge not present', () => {
    const given = {};
    const expected = 0;
    expect(getTotalIncoming('E', given)).toEqual(expected);
  });

  it('gets total incoming amount for edge, if no values present', () => {
    const given = { E: {} };
    const expected = 0;
    expect(getTotalIncoming('E', given)).toEqual(expected);
  });
});

describe('getTotalOutgoing', () => {
  it('gets total outgoing amount for edge', () => {
    const given = {
      S: { E: 1000, NW: 2000 },
      E: { S: 1000, NW: 2000 },
    };
    const expected = 4000;
    expect(getTotalOutgoing('NW', given)).toEqual(expected);
  });

  it('gets total outgoing amount for edge if no values present', () => {
    const given = {
      S: { E: 1000 },
      E: { S: 1000 },
    };
    const expected = 0;
    expect(getTotalOutgoing('NW', given)).toEqual(expected);
  });
});
