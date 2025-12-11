//@flow
import * as actionTypes from 'modules/auth/actionTypes';
import type { Coordinates } from 'modules/map/typedefs';

/**
 * Models
 */

export type DayTimes = {|
  morning: [string, string],
  afternoon: [string, string],
  evening: [string, string],
  night: [string, string],
|};

export type VehicleCroup = {|
  name: string,
  classes: Array<string>,
|};

export type Configuration = {|
  url: string,
  user: string,
  dayTimes: DayTimes,
  speedMetric: 'km/h' | 'mph',
  vehicleGroups: Array<VehicleCroup>,
|};

export type Address = {|
  street: string,
  postalCode: string,
  city: string,
  region: string,
  countryCode: string,
|};

export type Logo = {|
  url: string,
  width: string,
  height: string,
|};

export type AccountLinks = {|
  getInvitationLink: string,
  sendInvitation: string,
|};

export type Account = {|
  url: string,
  id: number,
  email: string,
  dateCreated: string,
  dateConfirmed: string,
  dateLastInvitationEmailSent: string,
  isActive: boolean,
  links: AccountLinks,
|};

export type Organization = {|
  id: number,
  url: string,
  masterDataId: string,
  name: string,
  unit: string,
  timezone: string,
  homepage: string,
  logo: Logo,
  address: Address,
  coordinates: Coordinates,
  nUsers: number,
  users: Account[],
  organizationAdminUser: Account,
  maxActiveUsers: number,
  isBeingDeleted: boolean,
  parentDistributor: string,
  maxQuota: number,
  currentQuota: number,
  billingCurrency: string,
  billingRatePerHour: number,
|};

export type User = {|
  id: number,
  url: string,
  email: string,
  firstName: string,
  lastName: string,
  honorificPrefix: string,
  honorificSuffix: string,
  organization: Organization,
|};

/**
 * Actions
 */
export type LoginAction = {|
  type: typeof actionTypes.LOGIN,
  payload: {
    email: string,
    password: string,
  },
|};

export type LogoutAction = {|
  type: typeof actionTypes.LOGOUT,
  payload: {},
|};

export type SetAccessTokenAction = {|
  type: typeof actionTypes.SET_ACCESS_TOKEN,
  payload: {
    accessToken: string,
  },
|};

export type SetTokenPairAction = {|
  type: typeof actionTypes.SET_TOKEN_PAIR,
  payload: {
    accessToken: string,
    refreshToken: string,
  },
|};

export type ResetPasswordAction = {|
  type: typeof actionTypes.RESET_PASSWORD,
  payload: {
    email: string,
  },
|};

export type ChangePasswordAction = {|
  type: typeof actionTypes.CHANGE_PASSWORD,
  payload: {
    password: string,
  },
|};
