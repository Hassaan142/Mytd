//@flow
import React from 'react';
import {  formatDateReadable } from 'i18n/util';
import type { Locale } from 'typedefs';
import CustomDayPicker from '../DayPicker/DayPicker';
import { useState, useRef, useEffect } from 'react';

import './styles.css'

type Props = {
  t: Function,
  locale: Locale,
  tz: string,
  disabled?: boolean,
  onChange: Date => void,
  value: Date | String,
  minDay?: Date,
  maxDay?: Date,
};

const DatePicker = (props: Props) => {
  const { t, locale, tz, onChange, disabled, value, minDay, maxDay } = props;
  const [isPickerOpen, setIsPickerOpen] = useState(false);
  const inputRef = useRef(null);
  const pickerRef = useRef(null);

  const handleInputClick = () => {
    setIsPickerOpen(true);
  };

  const handleDayClick = (day) => {
    onChange(day);
    setIsPickerOpen(false);
  };

  const handleClickOutside = (event) => {
    if (inputRef.current && inputRef.current.contains(event.target)) {
      return;
    }
    if (pickerRef.current && !pickerRef.current.contains(event.target)) {
      setIsPickerOpen(false);
    }
  };

  useEffect(() => {
    document.addEventListener('mousedown', handleClickOutside);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, []);

  return (
    <span>
      <input
        type="text"
        className='date_input'
        placeholder={t('Select day')}
        onClick={handleInputClick}
        value={formatDateReadable(value || null, locale, false)}
        ref={inputRef}
        style={{ verticalAlign: 'baseline' }}
        disabled={disabled}
        readOnly
      />
      {isPickerOpen && (
        <div ref={pickerRef} className="dailog">
          <CustomDayPicker
            mode="single"
            defaultMonth={value || null}
            selected={value || null}
            onDayClick={handleDayClick}
            disabled={
              minDay && maxDay
                ? {
                    before: minDay,
                    after: maxDay,
                  }
                : undefined
            }
          />
        </div>
      )}
    </span>
  );
};

export default DatePicker;