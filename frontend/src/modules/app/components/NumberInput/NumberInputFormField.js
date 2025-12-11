//@flow
import React, { useEffect, useState } from 'react';
import NumberInput from 'semantic-ui-react-numberinput';
import get from 'lodash/get';
import { FormTag } from '../BaseForm';
import { T } from 'lib/lioness';

type Props = {
  name: string,
  label: string,
  labelPointing?: 'above' | 'below' | 'left' | 'right',
  disabled?: boolean,
  value: string,
  formProps: {
    setFieldValue: (string, string) => void,
    saveErrors: {},
    validationErrors?: {},
  },
  minValue?: number,
  decimal?: boolean,
};

const NumberInputFormField = (props: Props) => {
  const { saveErrors, validationErrors } = props.formProps;
  const {
    value: initialValue = '0',
    labelPointing = 'above',
    decimal,
    name,
    label,
    formProps,
    disabled,
    minValue = 0,
  } = props;
  const [inputValue, setInputValue] = useState(initialValue);

  useEffect(() => {
    initialValue && setInputValue(initialValue);
  }, [initialValue]);

  const changeValue = newValue => {
    formProps.setFieldValue(name, newValue);
    setInputValue(newValue);
  };

  const error = get(saveErrors, name);
  const validationError = get(validationErrors, name);
  const errors = error || validationError;
  const errorComponent =
    !!errors &&
    errors.map((e, index) => (
      <FormTag pointing={labelPointing} key={index}>
        <T>{e.message}</T>
      </FormTag>
    ));

  return (
    <div className="inline field">
      <label style={{ minWidth: 150 }}>{label}</label>
      {!!errorComponent && labelPointing === 'below' && errorComponent}
      <div style={{ display: 'inline-block', maxWidth: 250 }}>
        <NumberInput
          name={name}
          value={inputValue?.toString() || initialValue?.toString() || '0'}
          disabled={disabled}
          minValue={minValue}
          valueType={decimal ? 'decimal' : 'integer'}
          precision={2}
          onChange={changeValue}
        />
        {!!errorComponent && labelPointing !== 'below' && errorComponent}
      </div>
    </div>
  );
};

export default NumberInputFormField;
