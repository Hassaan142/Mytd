//@flow
import React from 'react';
import DatePickerFragment from './DatePickerFragment';

type Props = {
  name: string,
  value: Date | string,
  form: {
    setFieldValue: (string, string) => void,
  },
  minDate: Date,
  maxDate: Date,
};

const DatePickerFormField = (props: Props) => {
  const {
    name,
    value,
    form: { setFieldValue },
  } = props;
  return (
    <DatePickerFragment
      {...props}
      onChangeDate={data => {
        if (data !== undefined) {
          typeof value === 'string'
            ? data.setHours(0, 0, 0, 0)
            : data.setHours(value.getHours(), value.getMinutes(), value.getSeconds(), 0);
        }
        setFieldValue(name, data === undefined ? null : data);
      }}
    />
  );
};

export default DatePickerFormField;
