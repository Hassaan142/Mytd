//@flow
import React, { Fragment, memo, useCallback } from 'react';
import isEmpty from 'lodash/isEmpty';
import { unflatten } from 'flattenizer';
import { T, useTranslators } from 'lib/lioness';
import { Divider, Form, Input, Message } from 'semantic-ui-react';

import { useSemanticUIFormik } from 'modules/app/hooks/forms';
import {
  FormBackButton,
  FormDeleteButton,
  FormErrorMessage,
  FormField,
  FormLabel,
  FormSaveButton,
  FormSection,
  FormSuccessMessage,
} from 'modules/app/components/BaseForm';
import TimezoneSelect from 'modules/app/components/TimezoneSelect';
import CountrySelect from 'modules/app/components/CountrySelect';
import UserSelect from 'modules/auth/components/UserSelect';
import type { Organization, User } from 'modules/auth/typedefs';
import DropzonePanel from 'modules/measurements/components/CreateReportScreen/DropzonePanel';
import { useUploadFileHandler } from 'modules/app/hooks';
import { useDecodedJwtToken } from 'modules/app/components/Root';
import OrganizationSelect from '../OrganizationSelect';
import { NumberInputFormField } from 'modules/app/components/NumberInput';
import { DropdownFormField } from 'modules/app/components/Dropdown';
import { CurrencyCodeVerboseNames } from 'lib/constants';
import CheckboxFormField from 'modules/app/components/Checkbox/CheckboxFormField';
import DatePickerFormField from 'modules/app/components/DatePicker/DatePickerFormField';

type Props = {
  id?: number,
  entity?: Organization,
  organizationType: 'customer' | 'distributor',
  user: User,
  isOwnOrganization: boolean,
  isSaving: boolean,
  isSuccess: boolean,
  hasErrors: boolean,
  saveErrors: any,
  onGoBack: Function,
  onDelete: Function,
  onSave: (*) => void,
};

const OrganizationForm = (props: Props) => {
  const {
    id,
    user = {},
    entity: {
      name,
      unit,
      timezone = user.organization && user.organization.timezone,
      homepage,
      masterDataId,
      address = { countryCode: user.organization && user.organization.address.countryCode },
      organizationAdminUser,
      nUsers = 0,
      maxActiveUsers = 3,
      phone,
      logo,
      parentDistributor,
      role,
      maxQuota,
      currentQuota,
      periodOfValidityStart,
      periodOfValidityEnd,
      billingCurrency,
    } = {},
    isSaving,
    hasErrors,
    isOwnOrganization,
    onSave,
    organizationType,
  } = props;
  const formik = useSemanticUIFormik({
    initialValues: {
      name,
      unit,
      ...(nUsers && { organizationAdminUser: organizationAdminUser && organizationAdminUser.url }),
      timezone,
      homepage,
      masterDataId,
      address,
      maxActiveUsers,
      phone,
      logo,
      parentDistributor: parentDistributor || (user.organization && user.organization.url),
      maxQuota: maxQuota || 0,
      currentQuota,
      periodOfValidityStart,
      periodOfValidityEnd,
      confirmPeriodValidityChange: false,
      quotaAddHours: 0,
      billingCurrency: (user.organization && user.organization.billingCurrency) || 'EUR',
    },
    onSubmit: values => {
      onSave(
        unflatten({
          ...values,
          maxQuota: parseInt(values.maxQuota) + parseInt(values.quotaAddHours),
        })
      );
    },
    enableReinitialize: !isSaving && !hasErrors,
    validateOnChange: false,
    validateOnBlur: false,
  });

  const {
    file,
    uploading,
    reset: uploadReset,
    uploadError,
    resetError,
    onUpload,
    uploaded,
    onResetState: onResetUploadState,
  } = useUploadFileHandler(true);
  const formProps = {
    ...props,
    ...formik,
    isSuccess: !uploadError && !resetError && (props.isSuccess || uploaded || uploadReset),
  };
  const userIsLoading = isEmpty(user);

  const uploadLogo = useCallback(
    (acceptedFiles: Array<*>) => {
      onUpload(acceptedFiles, `/organizations/${role}s/${id}/upload-logo/`, 'put');
    },
    [onUpload, id, role]
  );

  const removeLogo = useCallback(() => {
    onResetUploadState(`/organizations/${role}s/${id}/remove-logo/`, 'delete');
  }, [onResetUploadState, id, role]);

  const tokenDecoded = useDecodedJwtToken();
  const isSuperuser = tokenDecoded.isSuperuser;
  const isDistributor = tokenDecoded.isDistributor;

  const organizationIsCustomer = organizationType === 'customer';
  const { t, locale } = useTranslators();

  const periodOfValidityHasChanged =
    formik.values.periodOfValidityStart !== periodOfValidityStart ||
    formik.values.periodOfValidityEnd !== periodOfValidityEnd;
  const periodOfValidityNeedsConfirmation = periodOfValidityHasChanged && !isSuperuser;

  return (
    <Form onSubmit={formik.handleSubmit}>
      <FormErrorMessage formProps={formProps} />
      <FormSuccessMessage formProps={formProps} />

      {uploadError && (
        <Message
          color="red"
          content={<T>Could not upload file. Please ensure it is a valid image file.</T>}
        />
      )}
      {resetError && <Message color="red" content={<T>Could not remove logo.</T>} />}
      {!!id && (
        <Fragment>
          <FormSection icon="file image outline" title={<T>Logo image</T>} leadingDivider={false} />
          <DropzonePanel
            disabled={uploading || userIsLoading}
            isUploading={uploading}
            previewUri={uploadReset ? null : (file && file.preview) || (logo && logo.url)}
            onUpload={uploadLogo}
            onRemoveLogo={removeLogo}
          />
        </Fragment>
      )}

      {!isOwnOrganization && (
        <Fragment>
          <FormSection icon="cloud upload" title={<T>ERP</T>} />
          <FormField formProps={formProps} name="masterDataId" label={<T>ERP ID</T>} required />
        </Fragment>
      )}

      <FormSection icon="file outline" title={<T>Base data</T>} />

      <FormField formProps={formProps} name="name" label={<T>Name</T>} required />
      <FormField formProps={formProps} name="unit" label={<T>Unit</T>} />
      {!!id && (
        <FormField
          required={!!nUsers}
          formProps={formProps}
          name="organizationAdminUser"
          label={<T>Admin</T>}
          component={<UserSelect organizationId={id} disabled={!nUsers} loading={!user.id} />}
        />
      )}
      <FormField formProps={formProps} name="phone" type="tel" label={<T>Phone</T>} />
      <FormField formProps={formProps} name="homepage" label={<T>Homepage</T>} />
      <FormField
        formProps={formProps}
        name={'timezone'}
        label={<T>Timezone</T>}
        component={<TimezoneSelect disabled={userIsLoading} loading={userIsLoading} />}
        required
      />
      {isSuperuser && organizationIsCustomer && (
        <FormField
          formProps={formProps}
          name="parentDistributor"
          label={<T>Parent Distributor</T>}
          component={<OrganizationSelect search modelType={'distributor'} />}
        />
      )}

      <FormSection icon="map" title={<T>Address</T>} />
      <FormField formProps={formProps} name="address.street" label={<T>Street</T>} required />
      <Form.Group inline>
        <FormField
          formProps={formProps}
          name="address.postalCode"
          label={<T>Postal code / city</T>}
          minWidth={100}
          required
        />
        <FormField formProps={formProps} name="address.city" minWidth={300} required />
      </Form.Group>
      <FormField formProps={formProps} name="address.region" label={<T>Region</T>} />
      <FormField
        formProps={formProps}
        name="address.countryCode"
        label={<T>Country</T>}
        component={<CountrySelect disabled={userIsLoading} loading={userIsLoading} />}
        required
      />
      <FormSection icon="cog" title={<T>Configuration</T>} />
      <FormField
        formProps={formProps}
        type="number"
        name="maxActiveUsers"
        label={<T>Max. active users</T>}
        component={<Input autoComplete="none" min={1} max={100} />}
        required
      />

      {(isSuperuser || (isDistributor && organizationIsCustomer)) && (
        <Fragment>
          <FormSection icon="calendar" title={<T>Validity Period</T>} />

          <FormField
            formProps={formProps}
            name="periodOfValidityStart"
            label={<T>Start Date</T>}
            component={
              <DatePickerFormField
                t={t}
                locale={locale}
                tz={tokenDecoded.timezone}
                onChangeDate={date => formik.setFieldValue('periodOfValidityStart', date)}
              />
            }
            required={!isSuperuser}
          />

          <FormField
            formProps={formProps}
            name="periodOfValidityEnd"
            label={<T>End Date</T>}
            component={
              <DatePickerFormField
                t={t}
                locale={locale}
                tz={tokenDecoded.timezone}
                minDate={formik.values.periodOfValidityStart}
              />
            }
            required={!isSuperuser}
          />
          {periodOfValidityNeedsConfirmation && (
            <Message warning style={{ display: 'block' }}>
              <Message.Header>You must confirm the charge!</Message.Header>
              <p>
                <T>
                  Please confirm that DataCollect TrafficSystems GmbH charges for the selected time
                  period. If not otherwise agreed, DataCollect TrafficSystems GmbH will reach out to
                  you for billing.
                </T>
              </p>
              <Form.Group inline>
                <FormField
                  formProps={formProps}
                  name="confirmPeriodValidityChange"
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

      <FormSection icon="chart pie" title={<T>Quota</T>} />
      {isSuperuser && (
        <NumberInputFormField
          label={<T>Quota</T>}
          name="maxQuota"
          value={maxQuota}
          formProps={formProps}
          disabled={false}
        />
      )}
      {isSuperuser && (
        <NumberInputFormField
          label={<T>Used</T>}
          name="currentQuota"
          value={currentQuota}
          formProps={formProps}
          disabled={false}
        />
      )}
      <Form.Field inline>
        <FormLabel display={<T>Usage</T>} />
        <span>
          {currentQuota || 0}
          <T>h</T> / {maxQuota || 0}
          <T>h</T>
        </span>
      </Form.Field>

      {!isSuperuser && isDistributor && organizationIsCustomer && (
        <Fragment>
          {/* !Key is important to reset the state of the number field when the max quota has been changed! */}
          <NumberInputFormField
            key={maxQuota}
            label={<T>Add hours</T>}
            name="quotaAddHours"
            value={0}
            formProps={formProps}
            disabled={false}
          />
          {formik.values.quotaAddHours > 0 && (
            <Message warning style={{ display: 'block' }}>
              <Message.Header>You must confirm the charge!</Message.Header>
              <p>
                <T>
                  Please confirm that DataCollect TrafficSystems GmbH charges for adding quota
                  hours. If not otherwise agreed, DataCollect TrafficSystems GmbH will contact you
                  for billing purposes. Attention: The action cannot be undone.
                </T>
              </p>
              <Form.Group inline>
                <FormField
                  formProps={formProps}
                  name="confirmQuotaCharge"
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

      {(isSuperuser || (isDistributor && organizationIsCustomer)) && (
        <Fragment>
          <FormSection icon="file alternate outline" title={<T>Billing</T>} />
          <FormField
            formProps={formProps}
            name="billingCurrency"
            label={<T>Currency</T>}
            component={
              <DropdownFormField
                name="billingCurrency"
                value={billingCurrency}
                form={formProps}
                options={Object.entries(CurrencyCodeVerboseNames).reduce(
                  (acc, [key, value]) => ({ ...acc, [key]: value }),
                  {}
                )}
                style={{
                  maxWidth: 237,
                  width: '100%',
                }}
              />
            }
          />
        </Fragment>
      )}

      <Divider />
      <Form.Field>
        <FormSaveButton loading={userIsLoading} formProps={formProps} />
        {!!id && <FormDeleteButton loading={userIsLoading} formProps={formProps} />}
        <FormBackButton formProps={formProps} />
      </Form.Field>
    </Form>
  );
};

export default memo(OrganizationForm);
