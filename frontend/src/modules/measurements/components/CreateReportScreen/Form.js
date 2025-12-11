//@flow
import React, { memo } from 'react';
import { unflatten } from 'flattenizer';
import { T, useTranslators } from 'lib/lioness';
import { Divider, Form } from 'semantic-ui-react';

import { DateTimePickerFormField } from 'modules/app/components/DateTimePicker';
import { DropdownFormField } from 'modules/app/components/Dropdown';
import { RadioOptionsFormField } from 'modules/app/components/Radio';
import {
  FormBackButton,
  FormErrorMessage,
  FormField,
  FormSaveButton,
  FormSection,
} from 'modules/app/components/BaseForm';
import CountrySelect from 'modules/app/components/CountrySelect';
import { useSemanticUIFormik } from 'modules/app/hooks/forms';
import {
  WEEKDAYS,
  VEHICLE_CLASSES_READABLE,
  EXPORT_TIME_INTERVALS,
  VEHICLE_CLASSES,
  VEHICLE_CLASSES_COUNTRY_FLAG_EUROPE,
  VEHICLE_CLASSES_COUNTRY_MAP,
} from 'lib/constants';

import type { Configuration, User } from 'modules/auth/typedefs';
import type { Measurement } from 'modules/measurements/typedefs';
import LoadingSpinner from 'modules/app/components/LoadingSpinner';
import get from 'lodash/get';

type Props = {
  user: User,
  measurement: Measurement,
  configuration: Configuration,
  isLoadingConfiguration: boolean,
  isSaving: boolean,
  isSuccess: boolean,
  hasErrors: boolean,
  saveErrors: any,
  onGoBack: Function,
  onSave: Function,
};

const getStartDate = (measurement: Measurement): Date => {
  const d = new Date(measurement.dataStart || null);
  d.setMinutes(d.getMinutes() >= 5 ? 5 : 0);
  return d;
};

const getEndDate = (measurement: Measurement): Date => {
  const d = new Date(measurement.dataEnd || null);
  const minutes = d.getMinutes();
  if (minutes > 5) {
    d.setUTCHours(d.getUTCHours() + 1);
    d.setMinutes(0);
  } else if (minutes <= 5 && minutes > 0) {
    d.setMinutes(5);
  }
  return d;
};

const CreateReportForm = (props: Props) => {
  const {
    user: {
      organization: { name, phone, address: { street, postalCode, city, countryCode } = {} } = {},
      email,
    } = {},
    measurement = {},
    configuration,
    isLoadingConfiguration,
    onSave,
    isSaving,
    hasErrors,
  } = props;

  const { t, locale } = useTranslators();

  const vehicleClasses =
    measurement.dataSets &&
    Array.from(
      new Set(
        measurement.dataSets.flatMap(ds => get(ds, 'country', VEHICLE_CLASSES_COUNTRY_FLAG_EUROPE))
      )
    ).reduce((result, value) => [...result, ...VEHICLE_CLASSES_COUNTRY_MAP[value]], []);

  const formik = useSemanticUIFormik({
    initialValues: {
      authorInstitution: name,
      authorEmail: email,
      authorPhone: phone,
      street,
      postalCode,
      city,
      countryCode,
      format: 'pdf',
      weekdays: Object.keys(WEEKDAYS),
      configVehicleClasses: vehicleClasses,
      configStartDate: getStartDate(measurement),
      configEndDate: getEndDate(measurement),
      configTimeInterval: '00:10:00',
    },
    onSubmit: values => {
      onSave(unflatten(values));
    },
    enableReinitialize: !isSaving && !hasErrors,
    validateOnChange: false,
    validateOnBlur: false,
  });
  const formProps = { ...props, ...formik };

  const vehicleOptions = {
    ...(vehicleClasses || VEHICLE_CLASSES).reduce(
      (acc, vc) => ({ ...acc, [vc]: t(VEHICLE_CLASSES_READABLE[vc]) }),
      {}
    ),
    ...Object.entries(configuration.vehicleGroups || {}).reduce(
      (acc, [id, vg]) => ({
        ...acc,
        [id]: vg.name,
      }),
      {}
    ),
  };

  if (isLoadingConfiguration) {
    return <LoadingSpinner />;
  }

  const weekdays = {
    MON: t(WEEKDAYS.MON),
    TUE: t(WEEKDAYS.TUE),
    WED: t(WEEKDAYS.WED),
    THU: t(WEEKDAYS.THU),
    FRI: t(WEEKDAYS.FRI),
    SAT: t(WEEKDAYS.SAT),
    SUN: t(WEEKDAYS.SUN),
  };

  return (
    <Form onSubmit={formik.handleSubmit}>
      <FormSection icon="file pdf" title={<T>Report format</T>} leadingDivider={false} />
      <FormField
        formProps={formProps}
        name="format"
        component={
          <RadioOptionsFormField
            formProps={formProps}
            value={formik.values.format}
            options={[
              { value: 'pdf', label: 'PDF' },
              { value: 'xls', label: 'Excel' },
            ]}
          />
        }
      />

      <FormSection icon="file outline" title={<T>Organization</T>} />
      <FormField formProps={formProps} name="authorInstitution" label={<T>Name</T>} />
      <FormField formProps={formProps} name="authorPhone" label={<T>Phone</T>} />
      <FormField formProps={formProps} name="authorEmail" label={<T>E-Mail</T>} />

      <FormSection icon="map" title={<T>Address</T>} />
      <FormField formProps={formProps} name="street" label={<T>Street</T>} />
      <Form.Group inline>
        <FormField
          formProps={formProps}
          name="postalCode"
          label={<T>Postal code / city</T>}
          minWidth={100}
        />
        <FormField formProps={formProps} name="city" minWidth={300} />
      </Form.Group>
      <FormField
        formProps={formProps}
        name="countryCode"
        label={<T>Country</T>}
        component={<CountrySelect />}
      />

      <FormSection icon="time" title={<T>Times</T>} />
      <FormField
        formProps={formProps}
        name="weekdays"
        label={<T>Weekdays</T>}
        component={
          <DropdownFormField multiple={true} placeholder={t('Weekdays')} options={weekdays} />
        }
      />

      <FormSection icon="settings" title={<T>Misc</T>} />
      <FormField
        formProps={formProps}
        name="configVehicleClasses"
        label={<T>Vehicle classes</T>}
        component={
          <DropdownFormField
            multiple={true}
            placeholder={t('Vehicle classes')}
            options={vehicleOptions}
          />
        }
      />

      <FormField
        formProps={formProps}
        name="configStartDate"
        label={<T>Begin evaluation period</T>}
        component={
          <DateTimePickerFormField
            t={t}
            locale={locale}
            minDate={getStartDate(measurement)}
            maxDate={getEndDate(measurement)}
            timeInterval={5}
          />
        }
        required
      />

      <FormField
        formProps={formProps}
        name="configEndDate"
        label={<T>End evaluation period</T>}
        component={
          <DateTimePickerFormField
            t={t}
            locale={locale}
            minDate={getStartDate(measurement)}
            maxDate={getEndDate(measurement)}
            timeInterval={5}
          />
        }
        required
      />

      {formik.values.format === 'xls' && (
        <FormField
          formProps={formProps}
          name="configTimeInterval"
          label={<T>Time Interval</T>}
          component={
            <DropdownFormField
              multiple={false}
              placeholder={'10 Min'}
              options={EXPORT_TIME_INTERVALS}
            />
          }
        />
      )}

      <Divider />
      <Form.Field>
        <FormErrorMessage formProps={formProps} />
        <FormSaveButton formProps={formProps} content={<T>Download</T>} />
        <FormBackButton formProps={formProps} />
      </Form.Field>
    </Form>
  );
};

export default memo(CreateReportForm);
