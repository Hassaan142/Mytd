//@flow
import React, { memo, useCallback } from 'react';
import { DayPicker } from 'react-day-picker';
import { getWeekdays } from 'i18n/util';
import { T, useTranslators } from 'lib/lioness';

import styles from './styles.css';
import { Button } from 'semantic-ui-react'; // eslint-disable-line

type Props = {

};

const CustomDayPicker = memo((props: Props) => {
  const { mode, from, selected, disabled, onDayClick, ...rest } = props;
  const { t } = useTranslators();
  
  const NavButton = ({ classStyle }) => {
    return <div className={`nav_button ${classStyle}`} />;
  };

  const reset = () => {
    onDayClick(undefined);
  };

  return (
    <div>
      <DayPicker
        mode={mode}
        components={{
          IconLeft: () => (
            <NavButton classStyle={`prev_nav_button ${from ? 'hide_prev_nav' : ''}`} />
          ),
          IconRight: () => <NavButton classStyle="next_nav_button" />,
        }}
        selected={selected}
        disabled={disabled}
        formatters={{
          formatWeekdayName: (day) => getWeekdays(t)[day.getDay()],
        }}
        onDayClick={onDayClick}
        {...rest}
      />
      <Button size="mini" basic color="red" content={<T>Reset</T>} onClick={reset} />
    </div>
  );
});

CustomDayPicker.displayName = 'DayPicker';
export default CustomDayPicker;
