//@flow
import { padLeft, isArrayInArray } from './util';
const { describe, it, expect } = global;

describe('padLeft', () => {
  it('fills up with zeroes', () => {
    expect(padLeft(2, 4)).toEqual('0002');
  });

  it('fills up with other chars', () => {
    expect(padLeft(2, 4, '+')).toEqual('+++2');
  });

  it('returns value as string if no padding required', () => {
    expect(padLeft(200, 1, '+')).toEqual('200');
  });
});

describe('isArrayInArray', () => {
  it('detects array in array', () => {
    const given = [
      [0, 1],
      [1, 2],
    ];
    expect(isArrayInArray(given, [1, 2])).toBeTruthy();
  });
  it('does not detect nonexisting array in array', () => {
    const given = [
      [0, 1],
      [1, 2],
    ];
    expect(isArrayInArray(given, [2, 3])).toBeFalsy();
  });
});
