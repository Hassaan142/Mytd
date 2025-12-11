//@flow
import type { AppState, ChangeLanguageAction } from 'modules/app/typedefs';
import type { MapConfig } from 'modules/map/typedefs';
import type {
  LoginAction,
  LogoutAction,
  SetAccessTokenAction,
  SetTokenPairAction,
  ResetPasswordAction,
  ChangePasswordAction,
} from 'modules/auth/typedefs';
import type { Action as ReduxCrudStoreAction } from 'lib/comms_v2/actionTypes';
import { ROLE_DISTRIBUTOR, ROLE_CUSTOMER } from 'lib/constants';

/* =========================================================================
 * App State
 * ========================================================================= */
export type State = {|
  +app: AppState,
  +models: any,
  +router: any,
|};

/* =========================================================================
 * Actions
 * ========================================================================= */
export type BaseAction = { type: * };

export type Action =
  | ReduxCrudStoreAction
  | LoginAction
  | LogoutAction
  | ChangeLanguageAction
  | SetAccessTokenAction
  | SetTokenPairAction
  | ResetPasswordAction
  | ChangePasswordAction;

/* =========================================================================
 * Misc
 * ========================================================================= */
export type SystemConfig = {|
  apiRoot: string,
  fileUploadRoot: string,
  sentryEnvironment: string,
  grafanaDashboardHost: string,
|};

export type Config = {|
  map: MapConfig,
  system: SystemConfig,
|};

export type JwtToken = {|
  email: string,
  exp: number,
  su: boolean,
  jti: string,
  oadmin: number,
  orig_iat: number,
  oid: number,
  role: ROLE_DISTRIBUTOR | ROLE_CUSTOMER,
  uid: number,
  tz: string,
|};

export type ActionStatusSelection<T> = {
  id: ?string | number,
  pending: boolean,
  response?: T,
  error?: any,
};

export interface IStorageService {
  get(string): string | number | null;
  set(string, string | number): void;
  remove(string): void;
}

export type Locale = 'de' | 'en';
