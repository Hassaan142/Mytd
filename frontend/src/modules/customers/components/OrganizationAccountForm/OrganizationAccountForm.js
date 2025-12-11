//@flow
import React, { Fragment } from 'react';
import { unflatten } from 'flattenizer';
import { T } from 'lib/lioness';
import { Divider, Form } from 'semantic-ui-react';

import { useSemanticUIFormik } from 'modules/app/hooks/forms';
import {
  FormField,
  FormSection,
  FormErrorMessage,
  FormSuccessMessage,
  FormSaveButton,
  FormBackButton,
} from 'modules/app/components/BaseForm';
import type { Account } from 'modules/auth/typedefs';

type Props = {
  entity: Account,
  withPassword?: boolean,
  isSaving: boolean,
  isSuccess: boolean,
  hasErrors: boolean,
  saveErrors: any,
  onGoBack?: Function,
  onSave: (*) => void,
};

const OrganizationAccountForm = (props: Props) => {
  const { entity, onSave, withPassword, isSaving, hasErrors } = props;
  const formik = useSemanticUIFormik({
    initialValues: { ...entity, password: withPassword ? '' : undefined },
    onSubmit: values => {
      onSave(unflatten(values));
    },
    enableReinitialize: !isSaving && !hasErrors,
    validateOnChange: false,
    validateOnBlur: false,
  });
  const formProps = { ...props, ...formik };

  return (
    <Form onSubmit={formik.handleSubmit}>
      <FormErrorMessage formProps={formProps} />
      <FormSuccessMessage formProps={formProps} />
      {withPassword && (
        <Fragment>
          <FormSection icon="lock" title={<T>Password</T>} />
          <FormField
            type="password"
            formProps={formProps}
            name="password"
            label={<T>Password</T>}
          />
        </Fragment>
      )}
      <FormSection icon="user" title={<T>Personal data</T>} />
      <FormField formProps={formProps} name="firstName" label={<T>First name</T>} required />
      <FormField formProps={formProps} name="lastName" label={<T>Last name</T>} required />
      <FormField formProps={formProps} name="email" label={<T>E-Mail</T>} required />
      <FormField formProps={formProps} name="honorificPrefix" label={<T>Honorific prefix</T>} />
      <FormField formProps={formProps} name="honorificSuffix" label={<T>Honorific suffix</T>} />
      <Divider />
      <Form.Field>
        <FormSaveButton formProps={formProps} />
        <FormBackButton formProps={formProps} />
      </Form.Field>
    </Form>
  );
};

export default OrganizationAccountForm;
