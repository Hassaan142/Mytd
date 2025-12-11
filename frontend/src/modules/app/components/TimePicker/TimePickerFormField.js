//@flow
import React from 'react';
import TimePicker from './TimePicker';

type Props = {
  name: string,
  form: {
    setFieldValue: (string, string) => void,
  },
};

const TimePickerFormField = (props: Props) => {
  const {
    name,
    form: { setFieldValue },
  } = props;
  return <TimePicker {...props} onChange={data => setFieldValue(name, data)} />;
};

export default TimePickerFormField;
