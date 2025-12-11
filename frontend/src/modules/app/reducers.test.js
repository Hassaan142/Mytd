//@flow
import appReducer, { initialState } from 'modules/app/reducers';
import { changeLanguage } from 'modules/app/actionCreators';
const { describe, it, expect } = global;

describe('appReducer', () => {
  it('shows return initial state on login', () => {
    // $FlowFixMe
    const given = appReducer(initialState, { type: 'foo', payload: {} });
    const expected = {
      ...initialState,
    };
    expect(given).toEqual(expected);
  });
  it('changes language', () => {
    const given = appReducer(initialState, changeLanguage('de'));
    const expected = {
      ...initialState,
      languageCode: 'de',
    };
    expect(given).toEqual(expected);
  });
});
