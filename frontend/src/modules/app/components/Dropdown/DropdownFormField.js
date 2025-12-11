//@flow
import React from 'react';
import { Dropdown } from 'semantic-ui-react';

type DropdownOption = {
  [string]: string,
};

type Props = {
  name: string,
  disabled?: boolean,
  multiple?: boolean,
  error?: *,
  options: DropdownOption,
  value: string[],
  form: {
    setFieldValue: (string, string) => void,
  },
};

const DropdownFormField = (props: Props) => {
  const {
    value,
    name,
    form: { setFieldValue },
    options,
    multiple,
    ...rest
  } = props;

  return (
    <Dropdown
      {...rest}
      selection
      renderLabel={(label) => ({
        content: label.text,
      })}
      options={Object.keys(options).map((key) => ({
        key,
        value: key,
        text: options[key],
      }))}
      value={multiple ? value || [] : value}
      onChange={(e, { value }) => setFieldValue(name, value)}
      multiple={multiple}
    />
  );
};

export default DropdownFormField;
