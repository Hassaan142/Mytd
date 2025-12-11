//@flow
import React from 'react';
import { useTranslators } from 'lib/lioness';
import { Input, Form, Button } from 'semantic-ui-react';
import { useSemanticUIFormik } from 'modules/app/hooks/forms';

type Props = {
  saveErrors: any,
  onChange: Function,
  onCancel: Function,
  pending: boolean,
};

const passwordsOkay = (password1, password2) => password1 === password2 && !!password1;

const ChangePasswordForm = (props: Props) => {
  const { saveErrors, onChange, onCancel, pending } = props;
  const { t } = useTranslators();
  const formik = useSemanticUIFormik({
    initialValues: {},
    onSubmit: (values, { setSubmitting }) => {
      onChange(values.password1);
      setSubmitting(false);
    },
    validateOnChange: false,
    validateOnBlur: false,
  });

  return (
    <Form onSubmit={formik.handleSubmit}>
      <Form.Field inline>
        <Input
          id="password1"
          type="password"
          placeholder={t('Password')}
          disabled={pending}
          onChange={formik.handleChange}
          error={!!saveErrors.password}
          style={{ minWidth: 500 }}
          autoComplete="new-password"
        />
      </Form.Field>
      <Form.Field inline>
        <Input
          id="password2"
          type="password"
          placeholder={t('Repeat password')}
          disabled={pending}
          onChange={formik.handleChange}
          error={!!saveErrors.password}
          style={{ minWidth: 500 }}
          autoComplete="new-password"
        />
      </Form.Field>
      <Form.Field inline>
        <Button
          content={t('Cancel')}
          icon="close"
          negative
          labelPosition="left"
          loading={pending}
          disabled={pending}
          onClick={onCancel}
          type="button"
        />
        <Button
          content={t('Change password')}
          icon="lock"
          positive
          labelPosition="left"
          loading={pending}
          disabled={pending || !passwordsOkay(formik.values.password1, formik.values.password2)}
          type="submit"
        />
      </Form.Field>
    </Form>
  );
};

export { ChangePasswordForm as Form };
