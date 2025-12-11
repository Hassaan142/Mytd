//@flow
import React from 'react';
import { Button } from 'semantic-ui-react';
import { useTranslators } from 'lib/lioness';
import { useDecodedJwtToken } from '../Root';
import type { MeasurementTimeline } from 'modules/measurements/typedefs';
import TimelineRow from './TimelineRow';
import { clone } from 'lodash';
import Popup from './TimlineOverlapPopup';

type Props = {
  minDate: Date,
  maxDate: Date,
  timelines: Array<MeasurementTimeline>,
  updateTimelines: Function,
};

const TimelineList = (props: Props) => {
  const { minDate, maxDate, timelines, updateTimelines } = props;
  const decodedToken = useDecodedJwtToken();
  const { t, locale } = useTranslators();

  const addTimeline = () => {
    updateTimelines([
      ...timelines,
      { start: clone(minDate), end: clone(maxDate) },
      // { start: clone(minDate), end: clone(maxDate) },
    ]);
  };

  const updateTimelineFunction = (index, updateStart) => (date: Date) => {
    const updatedTimelines = clone(timelines);
    if (updateStart) updatedTimelines[index].start = date;
    else updatedTimelines[index].end = date;
    updateTimelines(updatedTimelines);
  };

  const removeTimelineFunction = (index) => () => {
    const updatedTimelines = clone(timelines);
    updatedTimelines.splice(index, 1);
    updateTimelines(updatedTimelines);
  };

  return (
    <>
      {timelines.map((timeline, index) => (
        <Popup
          key={index}
          disabled={!timeline.overlaps}
          content="This range overlaps with another. Please verify the timelines."
        >
          <div style={{ marginTop: 6 }}>
            <TimelineRow
              timeline={timeline}
              t={t}
              locale={locale}
              timezone={decodedToken.timezone}
              minDate={minDate}
              maxDate={maxDate}
              onUpdateStartDate={updateTimelineFunction(index, true)}
              onUpdateEndDate={updateTimelineFunction(index, false)}
              onRemove={removeTimelineFunction(index)}
            />
          </div>
        </Popup>
      ))}
      <div style={{ marginTop: 8, display: 'flex', justifyContent: 'right' }}>
        <Button positive onClick={addTimeline}>
          Add
        </Button>
      </div>
    </>
  );
};

export default TimelineList;
