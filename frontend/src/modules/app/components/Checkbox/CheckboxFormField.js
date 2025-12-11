//@flow
import React from 'react';
import { Checkbox } from 'semantic-ui-react';

type Props = {
  name?: string,
  disabled?: boolean,
  toggle?: boolean,
  value?: string,
  label?: string,
  formProps: {
    setFieldValue: (string, string) => void,
  },
  onChange?: Function,
};

const CheckboxFormField = (props: Props) => {
  const { name, formProps, disabled, value, label, toggle, onChange } = props;
  return (
    <Checkbox
      toggle={toggle || false}
      type="checkbox"
      name={name}
      disabled={disabled || false}
      checked={!!value || false}
      label={label}
      onChange={(e, { checked }) => {
        if (!formProps && onChange) {
          onChange(e);
          return;
        }
        formProps.setFieldValue(name, !!checked);
      }}
    />
  );
};

export default CheckboxFormField;
