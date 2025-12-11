//@flow
import React from 'react';
import DateTimePicker from './DateTimePicker';

type Props = {
  name: string,
  value: Date | string,
  form: {
    setFieldValue: (string, string) => void,
  },
  minDate: Date,
  maxDate: Date,
};

const DateTimePickerFormField = (props: Props) => {
  const {
    name,
    value,
    form: { setFieldValue },
  } = props;
  return (
    <DateTimePicker
      {...props}
      onChangeDate={data => {
        if (data !== void 0) {
          typeof value === 'string'
            ? data.setHours(0, 0, 0, 0)
            : data.setHours(value.getHours(), value.getMinutes(), value.getSeconds(), 0);
          setFieldValue(name, data);
        }
      }}
      onChangeTime={data => {
        const val = typeof value === 'string' ? new Date() : value;
        setFieldValue(
          name,
          new Date([val.getFullYear(), val.getMonth() + 1, val.getDate()].join('-') + ' ' + data)
        );
      }}
    />
  );
};

export default DateTimePickerFormField;
