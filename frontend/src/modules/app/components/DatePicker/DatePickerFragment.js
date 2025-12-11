// @flow
import React, { Fragment } from 'react';

import DatePicker from 'modules/app/components/DatePicker';

import type { Locale } from 'typedefs';

type Props = {
  t: Function,
  locale: Locale,
  tz: string,
  onChangeDate: Date => void,
  value: Date | String,
  minDate: Date,
  maxDate: Date,
};

const DatePickerFragment = (props: Props) => {
  const { t, locale, tz, onChangeDate, value, minDate, maxDate } = props;
  const dateValue = typeof value === 'string' ? (value === '' ? '' : new Date(value)) : value;
  return (
    <Fragment>
      <DatePicker
        t={t}
        locale={locale}
        tz={tz}
        onChange={onChangeDate}
        value={dateValue}
        minDay={minDate}
        maxDay={maxDate}
      />
    </Fragment>
  );
};

export default DatePickerFragment;
