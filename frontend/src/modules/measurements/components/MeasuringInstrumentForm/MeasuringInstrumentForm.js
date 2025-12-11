//@flow
import React, { Fragment } from 'react';
import { unflatten } from 'flattenizer';
import invert from 'lodash/invert';
import { T, useTranslators } from 'lib/lioness';
import { Divider, Form, Message } from 'semantic-ui-react';
import { INSTRUMENT_TYPES } from 'lib/constants';

import { useDecodedJwtToken } from 'modules/app/components/Root';
import { useSemanticUIFormik } from 'modules/app/hooks/forms';
import FormLabel from 'modules/app/components/BaseForm/FormLabel';
import { DropdownFormField } from 'modules/app/components/Dropdown';
import {
  FormBackButton,
  FormDeleteButton,
  FormErrorMessage,
  FormField,
  FormSaveButton,
  FormSection,
  FormSuccessMessage,
} from 'modules/app/components/BaseForm';
import OrganizationSelect from 'modules/customers/components/OrganizationSelect';
import MeasuringInstrumentArgosStatusInfo from './MeasuringInstrumentArgosStatusInfo';
import type { MeasuringInstrument } from 'modules/measurements/typedefs';
import DatePickerFormField from 'modules/app/components/DatePicker/DatePickerFormField';
import { NumberInputFormField } from 'modules/app/components/NumberInput';
import CheckboxFormField from 'modules/app/components/Checkbox/CheckboxFormField';
import * as i18nUtil from 'i18n/util';
import { BillingMethod } from 'modules/billing/typedefs';
import moment from 'moment';

type Props = {
  id?: string,
  instrumentType: string,
  entity?: MeasuringInstrument,
  entityMutate?: () => void,
  isSaving: boolean,
  isSuccess: boolean,
  hasErrors: boolean,
  saveErrors: any,
  onGoBack: Function,
  onDelete: Function,
  onSave: (*) => void,
};

const MAX_DATE_VALUE = 8640000000000000;
const MIN_DATE_VALUE = -MAX_DATE_VALUE;

const measuringInstrumentStatusComponents = {
  argos: MeasuringInstrumentArgosStatusInfo,
};

const getIsFlatRateActive = (flatRateStartDate, flatRateEndDate) => {
  return (
    flatRateEndDate &&
    moment().isBetween(
      new Date(flatRateStartDate || MIN_DATE_VALUE),
      new Date(flatRateEndDate || MAX_DATE_VALUE)
    )
  );
};
const getBillingMethod = (
  postpaidEnabled: boolean,
  flatRateStartDate,
  flatRateEndDate
): BillingMethod => {
  if (postpaidEnabled) return 'POSTPAID';

  if (getIsFlatRateActive(flatRateStartDate, flatRateEndDate)) return 'FLAT_RATE';
  return 'ORGANIZATION_QUOTA';
};

const MeasuringInstrumentForm = (props: Props) => {
  const {
    id,
    entity: {
      owner,
      instrumentType,
      serial,
      status,
      flatRateStartDate,
      flatRateEndDate,
      postpaidEnabled,
      postpaidRatePerHour,
      version,
    } = {},
    entityMutate,
    isSaving,
    hasErrors,
    onSave,
  } = props;

  const tokenDecoded = useDecodedJwtToken();
  const { t, locale } = useTranslators();
  const formik = useSemanticUIFormik({
    initialValues: {
      owner: owner && owner.url,
      instrumentType,
      serial,
      flatRateStartDate,
      flatRateEndDate,
      postpaidEnabled,
      postpaidRatePerHour,
      version,
    },
    validate: (values) => {
      const errors = {};
      if (values.flatRateStartDate && !values.flatRateEndDate) {
        errors.flatRateEndDate = t('This field is required.');
      } else if (values.flatRateStartDate > values.flatRateEndDate) {
        errors.flatRateStartDate = t('Start date can not be greater than end date.');
      }
      return errors;
    },
    onSubmit: (values) => {
      const unflattened = unflatten(values);
      if (unflattened.owner && typeof unflattened.owner !== 'string') {
        unflattened.owner = unflattened.owner.url;
      }
      onSave(unflattened);
    },
    enableReinitialize: !isSaving && !hasErrors,
    validateOnChange: false,
    validateOnBlur: false,
  });
  const formProps = { ...props, ...formik };

  const isSuperuser = tokenDecoded.isSuperuser;
  const isDistributor = tokenDecoded.isDistributor;

  const MeasuringInstrumentStatus = !!id && measuringInstrumentStatusComponents[instrumentType];
  const postPaidActive = formik.values.postpaidEnabled;
  const billingMethod = getBillingMethod(
    postPaidActive,
    formik.values.flatRateStartDate,
    formik.values.flatRateEndDate
  );
  const isFlatRateActive = getIsFlatRateActive(flatRateStartDate, flatRateEndDate);
  const canChangeBilling = isSuperuser || (isDistributor && !isFlatRateActive);
  const flatRateHasChanged =
    formik.values.flatRateStartDate !== flatRateStartDate ||
    formik.values.flatRateEndDate !== flatRateEndDate;
  const flatRateNeedsConfirmation =
    billingMethod === 'FLAT_RATE' && flatRateHasChanged && !isSuperuser;

  return (
    <>
      <Form onSubmit={formik.handleSubmit}>
        <FormErrorMessage formProps={formProps} />
        <FormSuccessMessage formProps={formProps} />

        <FormSection icon="file outline" title={<T>Base data</T>} />
        <Form.Field inline>
          {isSuperuser ? (
            <FormField
              required
              formProps={formProps}
              name="instrumentType"
              label={<T>Instrument type</T>}
              component={
                <DropdownFormField
                  placeholder={t('Instrument type')}
                  options={invert(INSTRUMENT_TYPES)}
                />
              }
            />
          ) : (
            <Fragment>
              <FormLabel display={t('Instrument type')} />
              {instrumentType}
            </Fragment>
          )}
        </Form.Field>
        {isSuperuser && (
          <FormField required formProps={formProps} name="serial" label={<T>Serial</T>} />
        )}
        {!!id && (
          <Fragment>
            {(isSuperuser || isDistributor) && (
              <>
                <FormField
                  required
                  formProps={formProps}
                  name="owner"
                  label={<T>Owner</T>}
                  component={
                    <OrganizationSelect
                      search
                      modelType={isSuperuser ? 'customerAndDistributor' : 'customer'}
                    />
                  }
                />
                <FormField
                  required
                  formProps={formProps}
                  name="version"
                  label={<T>System version</T>}
                  disabled
                />
              </>
            )}

            {MeasuringInstrumentStatus && (
              <>
                <MeasuringInstrumentStatus
                  measuringInstrument={props.entity}
                  measuringInstrumentMutate={entityMutate}
                  status={status}
                  tokenDecoded={tokenDecoded}
                />
              </>
            )}
          </Fragment>
        )}

        {canChangeBilling && (
          <Fragment>
            {/* Flat Rate */}
            <FormSection icon="calendar alternate" title={<T>Flat Rate</T>} />
            <FormField
              formProps={formProps}
              name="flatRateStartDate"
              label={<T>Start date</T>}
              component={
                <DatePickerFormField
                  t={t}
                  locale={locale}
                  tz={tokenDecoded.timezone}
                  minDate={formik.values.configStartDate}
                  maxDate={formik.values.configEndDate}
                />
              }
            />
            <FormField
              formProps={formProps}
              name="flatRateEndDate"
              label={<T>End date</T>}
              component={
                <DatePickerFormField
                  t={t}
                  locale={locale}
                  tz={tokenDecoded.timezone}
                  minDate={flatRateEndDate}
                  maxDate={formik.values.configEndDate}
                />
              }
            />
            {!isSuperuser && !isDistributor && (
              <Fragment>
                <Form.Field inline>
                  <FormLabel display={<T>Start date</T>} />
                  <span>
                    {i18nUtil.formatDateReadable(flatRateStartDate, locale, true)?.split(', ')[0] ||
                      '-'}
                  </span>
                </Form.Field>
                <Form.Field inline>
                  <FormLabel display={<T>End date</T>} />
                  <span>
                    {i18nUtil.formatDateReadable(flatRateEndDate, locale, true)?.split(', ')[0] ||
                      '-'}
                  </span>
                </Form.Field>
              </Fragment>
            )}

            {/* Postpaid */}
            <FormSection icon="cubes" title={<T>Flexible Postpaid</T>} />
            <FormField
              formProps={formProps}
              name="postpaidEnabled"
              label={<T>Postpaid Plan</T>}
              component={<CheckboxFormField toggle formProps={formProps} />}
            />
            <Form.Group inline>
              <NumberInputFormField
                label={<T>Rate Per Hour</T>}
                name="postpaidRatePerHour"
                value={postpaidRatePerHour}
                formProps={formProps}
                disabled={!postPaidActive}
                decimal
              />
              {owner && owner.billingCurrency}
            </Form.Group>
          </Fragment>
        )}

        <FormSection icon="file alternate outline" title={<T>Billing</T>} />
        <Form.Field inline>
          <FormLabel display={<T>Billing method</T>} />
          {billingMethod === 'POSTPAID' ? (
            <T>POSTPAID</T>
          ) : billingMethod === 'FLAT_RATE' ? (
            <T>FLAT RATE</T>
          ) : (
            <T>ORGANIZATION QUOTA</T>
          )}
        </Form.Field>
        {billingMethod === 'POSTPAID' && (
          <Fragment>
            <Form.Field inline>
              <FormLabel display={<T>Rate Per Hour</T>} />
              {formik.values.postpaidRatePerHour} {owner && owner.billingCurrency}
            </Form.Field>
          </Fragment>
        )}
        {billingMethod === 'FLAT_RATE' && (
          <Fragment>
            <Form.Field inline>
              <FormLabel display={<T>Start date</T>} />
              {i18nUtil
                .formatDateReadable(formik.values.flatRateStartDate, locale, false)
                ?.split(', ')[0] || '-'}
            </Form.Field>
            <Form.Field inline>
              <FormLabel display={<T>End date</T>} />
              {i18nUtil
                .formatDateReadable(formik.values.flatRateEndDate, locale, false)
                ?.split(', ')[0] || '-'}
            </Form.Field>
            {flatRateNeedsConfirmation && (
              <Message warning style={{ display: 'block' }}>
                <Message.Header>You must confirm the charge!</Message.Header>
                <p>
                  <T>
                    Please confirm that DataCollect TrafficSystems GmbH charges for activating the
                    flat rate. If not otherwise agreed, DataCollect TrafficSystems GmbH will contact
                    you for billing purposes. Attention: The flat rate cannot be changed afterwards.
                    Only once it has expired can a new flat rate be activated.
                  </T>
                </p>
                <Form.Group inline>
                  <FormField
                    formProps={formProps}
                    name="confirmFlatRateCharge"
                    component={<CheckboxFormField formProps={formProps} />}
                  />
                  <span style={{ fontWeight: 'bold' }}>
                    <T>Yes, I confirm!</T>
                  </span>
                </Form.Group>
              </Message>
            )}
          </Fragment>
        )}

        <Divider />
        <Form.Field>
          {(isSuperuser || isDistributor) && <FormSaveButton formProps={formProps} />}
          {isSuperuser && !!id && <FormDeleteButton formProps={formProps} />}
          <FormBackButton formProps={formProps} />
        </Form.Field>
      </Form>
    </>
  );
};

export default MeasuringInstrumentForm;
