//@flow
import { initialState as initialAppState } from 'modules/app/reducers';
import rootReducer from 'rootReducer';
import type { State } from 'typedefs';
const { describe, it, expect } = global;

const initialState: State = {
  app: initialAppState,
  router: {
    location: null,
  },
};

describe('rootReducer', () => {
  it('passthroughs non-logout action to reducers', () => {
    const state = {
      ...initialState,
    };
    //$FlowFixMe: Allow mock action
    expect(rootReducer(state, { type: 'TEST', payload: {} })).toEqual(state);
  });
});
