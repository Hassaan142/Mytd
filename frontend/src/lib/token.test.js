//@flow
import getDecodedToken from './token';
import mockStorageService from 'lib/mockStorageService';
const { describe, it, expect } = global;

describe('getDecodedToken', () => {
  it('gets decoded token', () => {
    const token =
      'eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9.eyJleHAiOjE1MjI0MDY5MTksIm9yaWdfaWF0IjoxNTIyMzIwNTE5LCJ1c2VyX2lkIjoxLCJvcmdhX2lkIjoxLCJlbWFpbCI6InNvQG9lcnRlbC5pdCIsImlzX3N1cGVydXNlciI6dHJ1ZSwiaXNfZGlzdHJpYnV0b3IiOnRydWV9.3Ctj3smTVGjzLDaIsKQm9vF2XYHVnCHx9ti9SEn3MVE';
    mockStorageService.set('token', token);
    const expected = {
      email: 'so@oertel.it',
      exp: 1522406919,
      is_distributor: true,
      is_superuser: true,
      orga_id: 1,
      orig_iat: 1522320519,
      user_id: 1,
    };
    expect(getDecodedToken(mockStorageService)).toEqual(expected);
  });
});
