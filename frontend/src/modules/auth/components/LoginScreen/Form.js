//@flow
import React from 'react';
import { T, useTranslators } from 'lib/lioness';
import { useSemanticUIFormik } from 'modules/app/hooks/forms';
import { Message, Input, Form, Button, Label } from 'semantic-ui-react';

type Props = {
  tokenStatus: any,
  onLogin: (string, string) => void,
};

const LoginForm = (props: Props) => {
  const { tokenStatus, onLogin } = props;
  const { t } = useTranslators();
  const formik = useSemanticUIFormik({
    initialValues: {
      email: '',
      password: '',
    },
    onSubmit: (values, { setSubmitting }) => {
      onLogin(values.email, values.password);
      setSubmitting(false);
    },
    validateOnChange: false,
    validateOnBlur: false,
  });

  return (
    <Form onSubmit={formik.handleSubmit}>
      {tokenStatus.error && (
        <Message color="red">
          <T>{tokenStatus.error.message || 'Login failed'}</T>
        </Message>
      )}
      <Form.Field>
        {!!formik.errors.email && !!formik.touched.email && (
          <Label pointing="below">{formik.errors.email}</Label>
        )}
        <Input
          id="email"
          fluid
          placeholder={t('E-Mail')}
          disabled={tokenStatus.pending}
          value={formik.values.email}
          onChange={formik.handleChange}
          error={formik.errors.email && formik.touched.email}
          autoComplete="email"
        />
      </Form.Field>
      <Form.Field>
        {!!formik.errors.password && !!formik.touched.password && (
          <Label pointing="below">{formik.errors.password}</Label>
        )}
        <Input
          id="password"
          type="password"
          fluid
          placeholder={t('Password')}
          disabled={tokenStatus.pending}
          value={formik.values.password}
          onChange={formik.handleChange}
          error={formik.errors.password && formik.touched.password}
          autoComplete="current-password"
        />
      </Form.Field>
      <Form.Field>
        <Button
          content={t('Login')}
          icon="checkmark"
          labelPosition="left"
          loading={tokenStatus.pending}
          disabled={tokenStatus.pending}
          type="submit"
          style={{ width: '100%' }}
        />
      </Form.Field>
    </Form>
  );
};

export { LoginForm as Form };
