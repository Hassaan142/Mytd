//@flow
import React from 'react';
import { Radio } from 'semantic-ui-react';

type RadioOption = {
  value: string,
  label: string,
};

type Props = {
  name: string,
  disabled: boolean,
  options: RadioOption[],
  value: string,
  formProps: {
    setFieldValue: (string, string) => void,
  },
};

const RadioOptionsFormField = (props: Props) => {
  const { value, options, name, formProps, disabled } = props;
  return (
    <div>
      {options.map(option => {
        return (
          <div style={{ marginBottom: 8 }} key={option.value}>
            <Radio
              toggle
              label={option.label}
              name={name}
              checked={value === option.value}
              value={option.value}
              disabled={disabled}
              onChange={(e, { value }) => formProps.setFieldValue(name, value)}
            />
            <br />
          </div>
        );
      })}
    </div>
  );
};

export default RadioOptionsFormField;
