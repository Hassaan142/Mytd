//@flow
import React from 'react';
import { T } from 'lib/lioness';
import { Form, Button } from 'semantic-ui-react';

import { useSemanticUIFormik } from 'modules/app/hooks/forms';
import { FormField } from 'modules/app/components/BaseForm';
import LeftRight from 'modules/app/components/LeftRight';

type Props = {
  saveErrors: any,
  onCancel: Function,
  onReset: Function,
  pending: boolean,
};

const ResetPasswordForm = (props: Props) => {
  const { onCancel, onReset, pending } = props;
  const formik = useSemanticUIFormik({
    initialValues: {
      email: '',
    },
    onSubmit: values => {
      onReset(values.email);
    },
    validateOnChange: false,
    validateOnBlur: false,
  });
  const formProps = { ...props, ...formik };

  return (
    <Form onSubmit={formik.handleSubmit}>
      <FormField
        style={{ minWidth: '0px' }}
        formProps={formProps}
        name="email"
        label={<T>E-Mail</T>}
        labelPointing="below"
        fluid
      />

      <LeftRight>
        <LeftRight.Cell>
          <Button
            content={<T>Cancel</T>}
            icon="close"
            negative
            labelPosition="left"
            loading={pending}
            disabled={pending}
            onClick={onCancel}
            type="button"
          />
        </LeftRight.Cell>
        <LeftRight.Cell textAlign="right">
          <Button
            content={<T>Reset password</T>}
            icon="repeat"
            positive
            labelPosition="left"
            loading={pending}
            disabled={!formik.values.email || pending}
            type="submit"
          />
        </LeftRight.Cell>
      </LeftRight>
    </Form>
  );
};

export { ResetPasswordForm as Form };
