//@flow
import padStart from 'lodash/padStart';
import flatten from 'lodash/flatten';
import range from 'lodash/range';
import { Dropdown } from 'semantic-ui-react';

type Props = {
  t: Function,
  selectedValue?: string,
  onChange: (string) => {},
  value: string,
  interval?: number,
  style?: any,
  minHours?: number,
  maxHours?: number,
};

const getDropdownValue = (hours: string, minutes: string) => `${hours}:${minutes}`;

const getSelected = (hours: string, minutes: string, selectedValue: string) => {
  const dropdownValue = getDropdownValue(hours, minutes);
  return { text: dropdownValue, value: dropdownValue, active: selectedValue === dropdownValue };
};

const getIntervalValues = (
  selectedValue?: string,
  interval?: number,
  minHours: number = 0,
  minMinutes: number = 0,
  maxHours: number = 23,
  maxMinutes: number = 60
) => {
  const availableHours = range(minHours, maxHours + 1, 1);
  return flatten(
    Array.from(availableHours, (hour, index) => {
      const isFirst = index === 0;
      const isLast = index === availableHours.length - 1;
      return range(
        isFirst ? minMinutes : 0,
        Math.min((isLast ? maxMinutes : 60) + interval || 30, 60),
        interval || 30
      ).map((minutes) =>
        getSelected(padStart(hour, 2, '0'), padStart(minutes, 2, '0'), selectedValue || '')
      );
    })
  );
};

const TimePicker = (props: Props) => {
  const {
    t,
    selectedValue,
    onChange,
    value,
    style,
    interval = 30,
    minHours,
    minMinutes,
    maxHours,
    maxMinutes,
  } = props;
  const intervalValues = getIntervalValues(
    selectedValue,
    interval,
    minHours,
    minMinutes,
    maxHours,
    maxMinutes
  );

  const isValidValue = intervalValues.some((option) => option.value === value);
  if (!isValidValue && intervalValues.length > 0) {
    onChange(intervalValues[0].value);
  }
  return (
    <Dropdown
      onChange={(_, { value }) => onChange(value)}
      placeholder={t('Day time')}
      selection
      options={intervalValues}
      value={value}
      style={style}
    />
  );
};

export default TimePicker;
