//@flow
import React from 'react';
import get from 'lodash/get';
import { T } from 'lib/lioness';
import { Icon, Input, Form, TextArea } from 'semantic-ui-react';
import { FormLabel, FormTag } from 'modules/app/components/BaseForm';

type FormProps = {
  values: { [string]: string },
  errors: *,
  touched: *,
  saveErrors: *,
  isSaving: boolean,
  isLoading: boolean,
  handleChange: Function,
};

type Props = {
  formProps: FormProps,
  name: string,
  labelPointing?: 'above' | 'below' | 'left' | 'right',
  type?: string,
  fluid?: boolean,
  label?: string,
  style?: *,
  required?: boolean,
  disabled?: boolean,
  component?: *,
  minWidth?: number,
  multiline?: boolean,
  disableMargin?: Boolean,
};

const FormField = (props: Props) => {
  const {
    values,
    errors: formErrors,
    saveErrors,
    isSaving,
    isLoading,
    handleChange,
    touched,
  } = props.formProps;
  const {
    type,
    name,
    fluid,
    labelPointing,
    minWidth,
    required,
    disabled,
    label,
    style={},
    multiline,
    component,
    disableMargin,
  } = props;

  const value = get(values, name);
  const error = get(saveErrors, name) || [];
  get(formErrors, name) && error.push({ message: formErrors[name] });

  const inputFieldProps = {
    name,
    fluid,
    type: type || 'text',
    value: value || '',
    disabled: (component && component.props.disabled) || disabled || isSaving || isLoading,
    onChange: handleChange,
    error: get(formErrors, name) || (saveErrors[name] && touched[name]),
  };
  const errorComponent =
    error.length &&
    error.map((e, index) => (
      <FormTag pointing={labelPointing} key={index}>
        <T>{e.message}</T>
      </FormTag>
    ));

  return (
    <Form.Group inline>
      {!!label && <FormLabel forElem={name} display={label} disableMargin={disableMargin} {...style}/>}
      {!!errorComponent && labelPointing === 'below' && errorComponent}
      {component ? (
        React.cloneElement(component, { ...inputFieldProps, form: { ...props.formProps } })
      ) : multiline ? (
        <TextArea {...inputFieldProps} style={{ width: 500 }} />
      ) : (
        <Input {...inputFieldProps} autoComplete="none" style={{ minWidth: minWidth || 500 }} />
      )}
      {required && <Icon name="star" style={{ marginLeft: 8 }} />}
      {!!errorComponent && labelPointing !== 'below' && errorComponent}
    </Form.Group>
  );
};

export default FormField;
