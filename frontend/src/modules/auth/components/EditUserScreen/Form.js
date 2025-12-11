//@flow
import React from 'react';
import { unflatten } from 'flattenizer';
import { T } from 'lib/lioness';
import { Divider, Form, Button } from 'semantic-ui-react';
import { useSemanticUIFormik } from 'modules/app/hooks/forms';
import {
  FormErrorMessage,
  FormField,
  FormSaveButton,
  FormSuccessMessage,
} from 'modules/app/components/BaseForm';
import type { User } from 'modules/auth/typedefs';

type Props = {
  entity: User,
  isSaving: boolean,
  isSuccess: boolean,
  hasErrors: boolean,
  saveErrors: any,
  onGotoChangePassword: Function,
  onSave: (*) => void,
};

const UserForm = (props: Props) => {
  const {
    entity: { firstName, lastName } = {},
    isSaving,
    onGotoChangePassword,
    onSave,
    hasErrors,
  } = props;
  const formik = useSemanticUIFormik({
    initialValues: { firstName, lastName },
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

      <FormField formProps={formProps} name="firstName" label={<T>First name</T>} required />
      <FormField formProps={formProps} name="lastName" label={<T>Last name</T>} required />

      <Divider />
      <Form.Field>
        <FormSaveButton formProps={formProps} />

        <Button
          basic
          content={<T>Change password</T>}
          icon="lock"
          labelPosition="left"
          disabled={isSaving}
          onClick={onGotoChangePassword}
        />
      </Form.Field>
    </Form>
  );
};

export default UserForm;
