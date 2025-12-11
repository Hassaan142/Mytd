//@flow
import React, { useCallback, Fragment } from 'react';
import { useTranslators } from 'lib/lioness';

import { useDecodedJwtToken } from 'modules/app/components/Root';
import LoadingSpinner from 'modules/app/components/LoadingSpinner';

import { formatDateReadable } from 'i18n/util';
import FastDatePicker from 'modules/app/components/FastDatePicker';

type Props = {
  isLoadingMeasurement: boolean,
  fromDate: Date,
  toDate: Date,
  dateType: string,
  onSetDateRange: Function,
};

export const getMsFromDateType = (type: String) => {
  if (type === 'year') {
    return 600 * 600 * 240 * 365;
  } else if (type === 'month') {
    return 600 * 600 * 240 * 30;
  } else if (type === 'week') {
    return 600 * 600 * 240 * 7;
  } else if (type === 'day') {
    return 600 * 600 * 240;
  }
};

const DateRangeSelection = (props: Props) => {
  const { isLoadingMeasurement, fromDate, toDate, dateType, onSetDateRange } = props;
  const { locale } = useTranslators();
  const tokenDecoded = useDecodedJwtToken();

  const setDateTypeCb = useCallback(
    (dateType: String) => {
      const to = new Date();
      const from = new Date(to - getMsFromDateType(dateType));
      onSetDateRange(from, to, dateType);
    },
    [onSetDateRange]
  );

  const dateRangeStr =
    !!fromDate && !!toDate
      ? `${formatDateReadable(fromDate, locale)} - ${formatDateReadable(
          toDate,
          locale,
          false,
          tokenDecoded.timezone
        )}`
      : '';

  if (isLoadingMeasurement) {
    return <LoadingSpinner />;
  }

  return (
    <Fragment>
      <div style={{ textAlign: 'center' }}>
        <p>
          <b>{dateRangeStr}</b>
        </p>
        <FastDatePicker onSetDateType={setDateTypeCb} initial={dateType} />
      </div>
    </Fragment>
  );
};

export default DateRangeSelection;
