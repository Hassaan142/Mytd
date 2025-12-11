//@flow
import React, { useState, useCallback } from 'react';
import { T } from 'lib/lioness';
import { Divider, Button, Header } from 'semantic-ui-react';
import { formatDateReadable } from 'i18n/util';
import LeftRight from 'modules/app/components/LeftRight';
import Form from './Form';
import type { Locale } from 'typedefs';

type Props = {
  locale: Locale,
};

const SelectTimeIntervalsScreen = (props: Props) => {
  const { locale } = props;
  const [fromTime, setFromTime] = useState();
  const [fromDate, setFromDate] = useState();
  const [toTime, setToTime] = useState();
  const [toDate, setToDate] = useState();
  const [price, setPrice] = useState();

  const onChangeTimeFrom = useCallback((fromTime: string) => {
    setFromTime(fromTime);
    setPrice(undefined);
  }, []);
  const onChangeDateFrom = useCallback((fromDate: Date) => {
    setFromDate(fromDate);
    setPrice(undefined);
  }, []);
  const onChangeTimeTo = useCallback((toTime: string) => {
    setToTime(toTime);
    setPrice(undefined);
  }, []);
  const onChangeDateTo = useCallback((toDate: Date) => {
    setToDate(toDate);
    setPrice(undefined);
  }, []);
  const checkPrice = useCallback(() => this.setPrice(30), []);

  const getTimeIntervalStrings = () => {
    const fromDateStr = fromDate ? formatDateReadable(fromDate, locale) : '';
    const toDateStr = toDate ? formatDateReadable(toDate, locale) : '';
    return {
      from: `${fromDateStr}, ${fromTime || ''}`,
      to: `${toDateStr}, ${toTime || ''}`,
    };
  };

  const datesComplete = [fromTime, fromDate, toTime, toDate].reduce((acc, val) => {
    return !acc ? false : !!val;
  }, true);
  const intervalStr = datesComplete ? getTimeIntervalStrings() : '';

  return (
    <div>
      <LeftRight segmented>
        <LeftRight.Cell>
          <Form
            type="from"
            date={'2017-12-20T13:00:00+02:00'}
            selectedDate={fromDate}
            onChangeDate={onChangeDateFrom}
            onChangeTime={onChangeTimeFrom}
          />
        </LeftRight.Cell>
        <LeftRight.Cell>
          <Form
            type="to"
            date={'2018-01-04T18:00:00+02:00'}
            selectedDate={toDate}
            onChangeDate={onChangeDateTo}
            onChangeTime={onChangeTimeTo}
          />
        </LeftRight.Cell>
      </LeftRight>
      <Divider />
      <LeftRight verticalAlign={'middle'}>
        <LeftRight.Cell>
          <LeftRight verticalAlign={'middle'}>
            <LeftRight.Cell style={{ flexBasis: '40%' }}>
              <Button
                basic
                positive
                content={<T>Check price</T>}
                disabled={!datesComplete}
                onClick={checkPrice}
              />
            </LeftRight.Cell>
            <LeftRight.Cell>
              <div>
                {intervalStr ? (
                  <div>
                    <strong>
                      {intervalStr.from} - <br />
                      {intervalStr.to}
                    </strong>
                  </div>
                ) : (
                  <T>No time interval selected</T>
                )}
              </div>
            </LeftRight.Cell>
          </LeftRight>
        </LeftRight.Cell>
        <LeftRight.Cell>
          <Header size="large">
            {price && (
              <span>
                <T>Total</T>: {price} €
              </span>
            )}
          </Header>
        </LeftRight.Cell>
      </LeftRight>
    </div>
  );
};

export default SelectTimeIntervalsScreen;
