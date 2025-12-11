//@flow
import React from 'react';
import MediaQuery from 'react-responsive';

export const BiggerThanMobile = ({ children }: { children: React$Node }) => (
  <MediaQuery query="(min-width: 769px)">{children}</MediaQuery>
);

export const SmallerThanTablet = ({ children }: { children: React$Node }) => (
  <MediaQuery query="(max-width: 768px)">{children}</MediaQuery>
);

export const BiggerThanTablet = ({ children }: { children: React$Node }) => (
  <MediaQuery query="(min-width: 1025px)">{children}</MediaQuery>
);

export const SmallerThanDesktop = ({ children }: { children: React$Node }) => (
  <MediaQuery query="(max-width: 1025px)">{children}</MediaQuery>
);
