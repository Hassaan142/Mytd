//@flow
import React, { memo, useState, useCallback, useEffect } from 'react';
import { unflatten } from 'flattenizer';
import { useTranslators, T } from 'lib/lioness';
import { Divider, Form } from 'semantic-ui-react';
import { useSemanticUIFormik } from 'modules/app/hooks/forms';
import {
  FormBackButton,
  FormErrorMessage,
  FormField,
  FormSaveButton,
  FormDeleteButton,
  FormSection,
  FormSuccessMessage,
} from 'modules/app/components/BaseForm';
import type { AddressLatLng } from 'modules/map/components/Geocoder';
import CountrySelect from 'modules/app/components/CountrySelect';
import { getMaxBounds } from 'modules/map/util';
import Geocoder from 'modules/map/components/Geocoder';
import LocationMap from 'modules/measurements/components/MeasuringSiteForm/LocationMap';
import omit from 'lodash/omit';
import type { MapProps } from 'modules/map/typedefs';
import isEmpty from 'lodash/isEmpty';

type Props = {
  entity: any,
  isSaving: boolean,
  isSuccess: boolean,
  hasErrors: boolean,
  saveErrors: any,
  onGoBack: Function,
  onDelete: Function,
  config: *,
  onSave: (*) => void,
};

const initialMapProps: MapProps = {
  zoom: 7,
  maxZoom: 19,
  minZoom: 3,
  maxBounds: getMaxBounds(),
  maxBoundsViscosity: 1.0,
};

const MeasurementSiteForm = (props: Props) => {
  const {
    config,
    entity: { id, name, coordinates, coordinates: { latitude, longitude } = {}, address } = {},
    onSave,
    isSaving,
    hasErrors,
  } = props;
  const { t } = useTranslators();
  const formik = useSemanticUIFormik({
    initialValues: {
      name,
      coordinates: !coordinates ? { latitude: 50.941346, longitude: 6.958238 } : coordinates,
      address,
    },
    onSubmit: (values) => {
      onSave(unflatten(values));
    },
    enableReinitialize: !isSaving && !hasErrors,
    validateOnChange: false,
    validateOnBlur: false,
  });
  const formProps = { ...props, ...formik };

  const [addressResults, setAddressResults] = useState([]);
  const [mapProps, setMapProps] = useState({
    ...initialMapProps,
    center: [formik.values.coordinates.latitude, formik.values.coordinates.longitude],
  });
  useEffect(() => {
    latitude &&
      longitude &&
      setMapProps({
        ...initialMapProps,
        center: [latitude, longitude],
      });
  }, [latitude, longitude]);
  const clearAddressResults = () => setAddressResults([]);

  const selectAddress = useCallback(
    (value: AddressLatLng) => {
      setMapProps({
        ...omit(mapProps, 'bounds'),
        center: [value.latLng.latitude, value.latLng.longitude],
        zoom: 14,
      });
    },
    [mapProps]
  );

  const updateLocation = useCallback(
    (coordinates: any) => {
      const { address, ...latlng } = coordinates;

      formik.setValues({
        ...formik.values,
        coordinates: latlng,
        address: isEmpty(address) || address == null ? {} : address,
        name: `${address.street ? `${address.street}, ` : ''}${
          address.postalCode ? `${address.postalCode} ` : ''
        }${address.city ? address.city : ''}`,
      });
    },
    [formik]
  );

  return (
    <Form onSubmit={formik.handleSubmit}>
      <FormErrorMessage formProps={formProps} />
      <FormSuccessMessage formProps={formProps} />

      <FormSection icon="map" title={<T>Location</T>} />
      <Geocoder
        placeholder={t('Search address')}
        results={addressResults}
        queryTemplate={config.map.geocoderQueryTemplate}
        onSelectAddress={selectAddress}
        onSetResults={setAddressResults}
        onCloseDropdown={clearAddressResults}
      />
      <Divider hidden style={{ margin: '3px' }} />
      <LocationMap
        mapProps={mapProps}
        config={config.map}
        geocodeAddress={true}
        location={formik.values.coordinates}
        onUpdateLocation={updateLocation}
        locationInitialUpdate={!id}
      />

      <FormSection icon="file outline" title={<T>Base data</T>} />
      <FormField formProps={formProps} name="name" label={<T>Name</T>} />

      <FormSection icon="map" title={<T>Address</T>} />
      <FormField formProps={formProps} name="address.street" label={<T>Street</T>} required />
      <FormField
        formProps={formProps}
        name="address.postalCode"
        label={<T>Postal code</T>}
        required
      />
      <FormField formProps={formProps} name="address.city" label={<T>City</T>} required />
      <FormField formProps={formProps} name="address.region" label={<T>Region</T>} />
      <FormField
        formProps={formProps}
        name="address.countryCode"
        label={<T>Country</T>}
        component={<CountrySelect />}
        required
      />
      <Divider />
      <Form.Field>
        <FormSaveButton formProps={formProps} />
        {id && <FormDeleteButton formProps={formProps} confirmationDialogDoubleConfirm={true} />}
        <FormBackButton formProps={formProps} />
      </Form.Field>
    </Form>
  );
};

export default memo(MeasurementSiteForm);
