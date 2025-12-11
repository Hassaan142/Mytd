//@flow
import * as actionTypes from 'modules/app/actionTypes';

/**
 * State
 */
export type AppState = {|
  +languageCode?: string,
|};

/**
 * Actions
 */
export type ChangeLanguageAction = {|
  type: typeof actionTypes.CHANGE_LANGUAGE,
  payload: {
    languageCode: string,
  },
|};

/**
 * Misc
 */
export type BreadcrumbType = {
  key: string,
  props: {
    match: {
      url: string,
    },
  },
};

export type BackendSystemInfo = {
  countingVersion: string,
  gitBranch: string,
  gitCommitHash: string,
};
