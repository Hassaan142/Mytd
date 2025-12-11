//@flow
import React, { useState, useEffect, memo } from 'react';
import { isBefore } from 'date-fns';

import CustomDayPicker from '../DayPicker/DayPicker';

type Props = {
  initialFrom?: Date,
  initialTo?: Date,
  onSetDateRange: (Date, Date) => void,
};

const isSelectingFirstDay = (from?: Date, to?: Date, day: Date) => {
  const isBeforeFirstDay = from && isBefore(day, from);
  const isRangeSelected = from && to;
  return !from || isBeforeFirstDay || isRangeSelected;
};

const RangePicker = memo((props: Props) => {
  const { initialFrom, initialTo, onSetDateRange } = props;
  const [from, setFrom] = useState(initialFrom);
  const [to, setTo] = useState(initialTo);
  const [enteredTo, setEnteredTo] = useState(initialTo);

  const handleDayClick = (day: Date) => {
    if (from && to && day >= from && day <= to) {
      return;
    }
    if (isSelectingFirstDay(from, to, day)) {
      setFrom(day);
      setTo(undefined);
      setEnteredTo(undefined);
    } else {
      setTo(day);
      setEnteredTo(day);
    }
  };

  const handleDayMouseEnter = (day: Date) => {
    if (!isSelectingFirstDay(from, to, day)) {
      setEnteredTo(day);
    }
  };

  useEffect(() => {
    if (from && to) {
      onSetDateRange(new Date(from), new Date(to));
    }
  }, [from, to, onSetDateRange]);

  const modifiers = { start: from, end: enteredTo };
  const disabledDays = { before: from };
  const selectedDays = { from: from, to: enteredTo };

  return (
    <div>
      <CustomDayPicker
        mode="range"
        from={from}
        selected={selectedDays}
        disabled={disabledDays}
        modifiers={modifiers}
        onDayClick={handleDayClick}
        onDayMouseEnter={handleDayMouseEnter}
      />
    </div>
  );
});

RangePicker.displayName = 'RangePicker';
export default RangePicker;
