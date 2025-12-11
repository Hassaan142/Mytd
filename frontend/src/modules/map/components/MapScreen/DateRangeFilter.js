//@flow
import React, { useState, useCallback, memo, Fragment } from 'react';
import { T } from 'lib/lioness';
import { Button, Header, Transition } from 'semantic-ui-react';
import RangePicker from 'modules/app/components/RangePicker/RangePicker';
import LeftRight from 'modules/app/components/LeftRight/LeftRight';
import generator from 'generate-password-browser';

type Props = {
  isVisible: boolean,
  dateRangeStr: string,
  onSetDateRange: Function,
  onToggleRangePicker: () => {},
};

const DateRangeFilter = (props: Props) => {
  const { dateRangeStr, isVisible, onSetDateRange, onToggleRangePicker } = props;
  const [animationDone, setAnimationDone] = useState(true);
  const reset = useCallback(() => onSetDateRange(), [onSetDateRange]);

  return (
    <Fragment>
      <Transition
        unmountOnHide={true}
        mountOnShow={true}
        visible={isVisible}
        animation="fade"
        duration={400}
        onStart={() => setAnimationDone(false)}
        onComplete={() => setAnimationDone(true)}
      >
        <div>
          <RangePicker onSetDateRange={onSetDateRange} />
          <Button
            size="tiny"
            basic
            color="red"
            content={<T>Cancel</T>}
            onClick={onToggleRangePicker}
          />
        </div>
      </Transition>
      {!isVisible && animationDone && (
        <div>
          {dateRangeStr && (
            <Header size="small">
              <T>Date range</T>
            </Header>
          )}
          <LeftRight segmented={false}>
            <LeftRight.Cell width={dateRangeStr ? 6 : 8}>
              <div>{dateRangeStr || <T>No date range selected</T>}</div>
            </LeftRight.Cell>
            <LeftRight.Cell textAlign="right" width={dateRangeStr ? 10 : 8}>
              <Button
                size="mini"
                basic
                content={<T>Select date range</T>}
                onClick={onToggleRangePicker}
              />
              {dateRangeStr && (
                <Button size="mini" basic color="red" content={<T>Reset</T>} onClick={reset} />
              )}
            </LeftRight.Cell>
          </LeftRight>
        </div>
      )}
    </Fragment>
  );
};

export default memo(DateRangeFilter);
