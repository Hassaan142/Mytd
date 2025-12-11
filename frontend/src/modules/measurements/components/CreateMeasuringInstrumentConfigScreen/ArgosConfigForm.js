//@flow
import React, { Fragment, useState } from 'react';
import { unflatten } from 'flattenizer';
import { T, useTranslators } from 'lib/lioness';
import { Divider, Form } from 'semantic-ui-react';
import { VIDEO_QUALITY_SETTINGS } from 'lib/constants';

import { useSemanticUIFormik } from 'modules/app/hooks/forms';
import { useDecodedJwtToken } from 'modules/app/components/Root';
import { DropdownFormField } from 'modules/app/components/Dropdown';
import CheckboxFormField from 'modules/app/components/Checkbox/CheckboxFormField';
import {
  FormBackButton,
  FormErrorMessage,
  FormField,
  FormSaveButton,
  FormSection,
  FormSuccessMessage,
} from 'modules/app/components/BaseForm';
import { generatePassword } from 'modules/app/util';
import type { Organization } from 'modules/auth/typedefs';
import invert from 'lodash/invert';
import { MeasuringInstrumentArgosStatus } from '../../typedefs';
import { defaultInitialGuiAdminUsername } from './defaultValues';

type Props = {
  owner: Organization,
  measuringInstrumentStatus: MeasuringInstrumentArgosStatus,
  isSaving: boolean,
  isSuccess: boolean,
  hasErrors: boolean,
  isLoading: boolean,
  saveErrors: any,
  onSave: (*) => void,
};

const ArgosConfigForm = (props: Props) => {
  const { owner = {}, measuringInstrumentStatus, isSaving, hasErrors, onSave, isLoading } = props;
  const { t } = useTranslators();
  const name = owner ? owner.name : '';
  const homepage = owner ? owner.homepage : '';
  const defaultGuiAdminPassword = measuringInstrumentStatus
    ? measuringInstrumentStatus.defaultGuiAdminPassword
    : '';
  const defaultGuiAdminUsername = measuringInstrumentStatus
    ? measuringInstrumentStatus.defaultGuiAdminUsername
    : '';
  const [password] = useState(generatePassword());
  const tokenDecoded = useDecodedJwtToken();
  const formik = useSemanticUIFormik({
    initialValues: {
      guiUsername: name && name.toLowerCase().replace(/\s/g, ''),
      guiPassword: password,
      guiAdminUsername: defaultGuiAdminUsername || defaultInitialGuiAdminUsername,
      guiAdminPassword: defaultGuiAdminPassword,
      guiCustomerName: name,
      guiCustomerDescription: homepage,
      debugMode: false,
      recordVideo: false,
      videoQuality: null,
      distanceMeasurement: false,
      batteryType: 3,
      batteryTaHours: 24,
      batteryStandbyHours: 72,
      batteryCount: 1,
    },
    onSubmit: values => {
      if (!values.recordVideo) {
        values.videoQuality = formik.initialValues.videoQuality;
      }

      onSave(unflatten(values));
    },
    enableReinitialize: !isSaving && !hasErrors,
    validateOnChange: false,
    validateOnBlur: false,
  });

  const formProps = { ...props, ...formik, isLoading: isLoading };
  const isSuperuser = tokenDecoded.isSuperuser;
  const isDistributor = tokenDecoded.isDistributor;

  return (
    <Form onSubmit={formik.handleSubmit}>
      <FormErrorMessage formProps={formProps} />
      <FormSuccessMessage formProps={formProps} />

      <FormSection icon="file outline" title={<T>Base data</T>} />
      <FormField formProps={formProps} name="guiUsername" label={<T>Username</T>} required />
      <FormField formProps={formProps} name="guiPassword" label={<T>Password</T>} required />
      {isSuperuser && (
        <Fragment>
          <FormField
            formProps={formProps}
            name="guiAdminUsername"
            label={<T>Admin Username</T>}
            required
            disabled
          />
          <FormField
            formProps={formProps}
            name="guiAdminPassword"
            label={<T>Admin Password</T>}
            required
          />
        </Fragment>
      )}
      <FormField formProps={formProps} name="guiCustomerName" label={<T>Name</T>} required />
      <FormField formProps={formProps} name="guiCustomerDescription" label={<T>Description</T>} />
      <FormField
        formProps={formProps}
        name="distanceMeasurement"
        label={<T>Distance measurement</T>}
        component={<CheckboxFormField formProps={formProps} />}
      />
      {(isSuperuser || isDistributor) && (
        <Fragment>
          <FormSection icon="settings" title={<T>Advanced</T>} />
          {isSuperuser && (
          <FormField
            formProps={formProps}
            name="debugMode"
            label={<T>Debug mode</T>}
            component={<CheckboxFormField formProps={formProps} />}
          />
          )}
          <FormField
            formProps={formProps}
            name="recordVideo"
            label={<T>Record video</T>}
            component={<CheckboxFormField formProps={formProps} />}
          />
          {formProps.values.recordVideo && (
            <FormField
              formProps={formProps}
              name="videoQuality"
              required
              label={<T>Video Quality</T>}
              component={
                <DropdownFormField
                  placeholder={t('Video Quality')}
                  options={invert(VIDEO_QUALITY_SETTINGS)}
                />
              }
            />
          )}
          <FormField
            formProps={formProps}
            name="batteryType"
            label={<T>Battery type</T>}
            type="number"
          />
          <FormField
            formProps={formProps}
            name="batteryTaHours"
            label={<T>Battery ta hours</T>}
            type="number"
          />
          <FormField
            formProps={formProps}
            name="batteryStandbyHours"
            label={<T>Battery standby hours</T>}
            type="number"
          />
          <FormField
            formProps={formProps}
            name="batteryCount"
            label={<T>Battery count</T>}
            type="number"
          />
        </Fragment>
      )}
      <Divider />
      <Form.Field>
        <FormSaveButton formProps={formProps} />
        <FormBackButton formProps={formProps} />
      </Form.Field>
    </Form>
  );
};

export default ArgosConfigForm;
