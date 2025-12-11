//@flow
import React from 'react';
import DateTimePicker from '../DateTimePicker';
import moment from 'moment/moment';
import type { MeasurementTimeline } from 'modules/measurements/typedefs';
import './styles.css';
import { Button } from 'semantic-ui-react';
import { T } from 'lib/lioness';

type Props = {
  timeline: MeasurementTimeline,
  t: Object,
  locale: string,
  timezone: string,
  minDate: Date,
  maxDate: Date,
  onUpdateStartDate: (Date) => void,
  onUpdateEndDate: (Date) => void,
  onRemove: () => void,
};

const getTimeFromDate = (date: Date) => {
  const hours = date.getHours();
  const minutes = date.getMinutes();

  return `${hours.toString().padStart(2, '0')}:${minutes.toString().padStart(2, '0')}`;
};

const compileDate = (date: Date, time: string) => {
  const [hours, minutes] = time.split(':');
  date.setHours(hours);
  date.setMinutes(minutes);
  date.setSeconds(0);
  return date;
};

const TimelineRow = (props: Props) => {
  const { t, locale, timeline, minDate, maxDate, onUpdateStartDate, onUpdateEndDate, onRemove } =
    props;
  const effectiveEndMinDate = moment(timeline.start).add(1, 'hour').toDate();

  const onChangeFunction = (updateStart: boolean, updateDate) => (value: Date | string) => {
    if (updateStart) {
      const newStartDate = value < maxDate ? value : moment(maxDate).startOf('day').toDate();
      onUpdateStartDate(newStartDate > minDate ? newStartDate : minDate);
      const diff = (timeline.end - newStartDate) / (1000 * 60);
      if (diff < 60) {
        const newEndDate = moment(timeline.start).add(1, 'hour').toDate();
        onUpdateEndDate(newEndDate < maxDate ? newEndDate : maxDate);
      }
    } else {
      onUpdateEndDate(value < maxDate ? value : maxDate);
    }
  };

  const labelDivStyle = { color: timeline.overlaps ? 'red' : 'black' };

  // TODO: Hassan: Verify with Markus, Timeline min and max calculations are off by 0-60 minutes. Is this a
  //  a big enough issue to write extra code to handle min-max edges more efficiently?
  return (
    <div
      className={'modalTimelinePicker'}
      style={{ display: 'flex', justifyContent: 'center', flexWrap: 'wrap', gap: 16 }}
    >
      <div>
        <div style={labelDivStyle}>
          <T>Fragment Start</T>
        </div>

        <DateTimePicker
          t={t}
          locale={locale}
          onChange={onChangeFunction(true)}
          value={timeline.start}
          minDate={minDate}
          maxDate={moment(maxDate).add(-1, 'hour').toDate()}
          startTimePicker
        />
      </div>
      <div>
        <div style={labelDivStyle}>
          <T>Fragment End</T>
        </div>
        <DateTimePicker
          t={t}
          locale={locale}
          onChange={onChangeFunction(false)}
          value={timeline.end}
          minDate={effectiveEndMinDate}
          maxDate={maxDate}
        />
      </div>
      <Button
        icon={'close'}
        basic
        negative
        style={{ marginTop: 'auto', marginBottom: 1 }}
        onClick={onRemove}
      />
    </div>
  );
};

export default TimelineRow;
