//@flow
import React from 'react';
import { T } from 'lib/lioness';

export default [
  { path: '/', breadcrumb: () => <T>Start</T> },
  { path: '/measuring-instruments', breadcrumb: () => <T>Measuring instruments</T> },
  { path: '/measuring-instruments/new', breadcrumb: () => <T>Create new</T> },
  { path: '/measuring-instruments/:instrumentType/edit/:id', breadcrumb: () => <T>Edit</T> },
  {
    path: '/measuring-instruments/:instrumentType/edit/:measuringInstrumentId/configurations',
    breadcrumb: () => <T>Configurations</T>,
  },
  {
    path: '/measuring-instruments/:instrumentType/edit/:measuringInstrumentId/configurations/new',
    breadcrumb: () => <T>New</T>,
  },
  {
    path: '/measuring-instruments/:instrumentType/edit/:measuringInstrumentId/configurations/:id',
    breadcrumb: () => <T>View</T>,
  },
  {
    path: '/measuring-instruments/:instrumentType/edit/:measuringInstrumentId/patches',
    breadcrumb: () => <T>Patches</T>,
  },
  {
    path: '/measuring-instruments/:instrumentType/edit/:measuringInstrumentId/updates',
    breadcrumb: () => <T>Updates</T>,
  },
  { path: '/distributors', breadcrumb: () => <T>Distributors</T> },
  { path: '/distributors/new', breadcrumb: () => <T>Create new</T> },
  { path: '/distributors/edit/:id', breadcrumb: () => <T>Edit</T> },
  { path: '/customers', breadcrumb: () => <T>Customers</T> },
  { path: '/customers/new', breadcrumb: () => <T>Create new</T> },
  { path: '/customers/edit/:id', breadcrumb: () => <T>Edit</T> },
  { path: '/customers/edit/:organizationId/accounts', breadcrumb: () => <T>Accounts</T> },
  { path: '/customers/edit/:organizationId/accounts/new', breadcrumb: () => <T>New</T> },
  { path: '/customers/edit/:organizationId/accounts/edit/:id', breadcrumb: () => <T>Edit</T> },
  { path: '/customers/edit/:organizationId/billing', breadcrumb: () => <T>Billing History</T> },
  { path: '/distributors/edit/:organizationId/accounts', breadcrumb: () => <T>Accounts</T> },
  { path: '/distributors/edit/:organizationId/accounts/new', breadcrumb: () => <T>New</T> },
  { path: '/distributors/edit/:organizationId/accounts/edit/:id', breadcrumb: () => <T>Edit</T> },
  { path: '/distributors/edit/:organizationId/billing', breadcrumb: () => <T>Billing History</T> },
  { path: '/user/accounts', breadcrumb: () => <T>Organization</T> },
  { path: '/user/organization', breadcrumb: () => <T>Organization</T> },
  { path: '/user/:id', breadcrumb: () => <T>User profile</T> },
  { path: '/user/:id/password', breadcrumb: () => <T>Change password</T> },
  { path: '/measurements/new', breadcrumb: () => <T>Create measurement</T> },
  { path: '/measurements/:instrumentType/:id', breadcrumb: () => <T>Measurement</T> },
  { path: '/measurements/:instrumentType/:id/edit', breadcrumb: () => <T>Edit</T> },
  {
    path: '/measurements/:instrumentType/:id/create-report',
    breadcrumb: () => <T>Create report</T>,
  },
  { path: '/compare-measurements', breadcrumb: () => <T>Compare measurements</T> },
  { path: '/measuring-sites/new', breadcrumb: () => <T>Create new measuring site</T> },
  { path: '/measuring-sites/:id', breadcrumb: () => <T>Edit measuring site</T> },
  { path: '/measuring-sites/:id/measurements/new', breadcrumb: () => <T>Upload measurement</T> },
  { path: '/tasks', breadcrumb: () => <T>My Tasks</T> },
  { path: '/system-info', breadcrumb: () => <T>Backend System Information</T> },
  { path: '/postpaid-billing', breadcrumb: () => <T>Postpaid Billing Dashboard</T> },
];
