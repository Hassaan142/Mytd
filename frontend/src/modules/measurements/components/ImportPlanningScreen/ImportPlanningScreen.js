//@flow
import React, { Fragment, useEffect, useState } from 'react';
import { isEqual } from 'lodash';
import { T, useTranslators } from 'lib/lioness';
import { Checkbox, Header, Popup, Segment } from 'semantic-ui-react';
import type { FileValidityData, MeasurementTimeline } from '../../typedefs';

import TimelineList from 'modules/app/components/TimelineList/TimelineList';
import { formatDateReadable } from 'i18n/util';
import LoadingSpinner from 'modules/app/components/LoadingSpinner';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import { fetchCollection } from 'lib/comms_v2/actionCreators';
import { ErrorMessage } from 'modules/app/components/StatusMessages';

type Props = {
  verificationResponse: Array<FileValidityData>,
  error: Object,
  onSetError: Function,
  nextButtonDisabledByPlanningScreen: boolean,
  setNextButtonDisabledByPlanningScreen: (boolean) => void,
  timelines: Array<MeasurementTimeline>,
  setTimelines: (Array<MeasurementTimeline>) => void,
  importTracks: boolean,
  setImportTracks: (boolean) => void,
  updateCanBePlanned: (boolean) => void,
  verifyingEnvelopes: boolean,
  canPlan: boolean,
  getShorterMeasurement: () => FileValidityData,
};

export const calculateHourDifference = (d1: string | Date, d2: string | Date, ceil = false) => {
  if (typeof d1 === 'string') d1 = new Date(d1);
  if (typeof d2 === 'string') d2 = new Date(d2);
  const hourDifference = Math.abs(d1 - d2) / 36e5;
  return ceil ? Math.ceil(hourDifference) : hourDifference;
};

export const calculateHourDifferenceForBilling = (...args) => {
  const hourDifference = calculateHourDifference(...args);
  const fullHours = Math.floor(hourDifference);
  const remainingMinutes = (hourDifference - fullHours) * 60;
  return remainingMinutes > 10 ? fullHours + 1 : fullHours;
};

const isWithinFlatRateRange = (flatRateStart, flatRateEnd) => {
  const currentDate = new Date();
  return (
    (flatRateStart || flatRateEnd) &&
    ((flatRateStart && flatRateEnd && flatRateStart < currentDate && currentDate < flatRateEnd) ||
      (flatRateStart && !flatRateEnd && currentDate > flatRateStart) ||
      (!flatRateStart && flatRateEnd && currentDate < flatRateEnd))
  );
};

const getBillingType = (verificationResponse) => {
  if (!verificationResponse) return;

  const flatRateStart =
    verificationResponse[0]?.instrument.flatRateStartDate &&
    new Date(verificationResponse[0].instrument.flatRateStartDate);
  const flatRateEnd =
    verificationResponse[0]?.instrument.flatRateEndDate &&
    new Date(verificationResponse[0].instrument.flatRateEndDate);
  const postpaidEnabled = verificationResponse[0]?.instrument.postpaidEnabled;

  return isWithinFlatRateRange(flatRateStart, flatRateEnd)
    ? 'flat-rate'
    : postpaidEnabled
      ? 'postpaid'
      : 'quota';
};

const ImportPlanningScreen = (props: Props) => {
  const { locale } = useTranslators();
  const {
    verificationResponse,
    error,
    nextButtonDisabledByPlanningScreen,
    setNextButtonDisabledByPlanningScreen,
    timelines,
    setTimelines,
    importTracks,
    setImportTracks,
    verifyingEnvelopes,
    canPlan,
    getShorterMeasurement,
  } = props;
  const [quotaExceedError, setQuotaExceedError] = useState(null);
  const [timelinesHaveOverlaps, setTimelinesHaveOverlaps] = useState(false);
  const shorterMeasurement = getShorterMeasurement();
  const measurementStartDate =
    shorterMeasurement?.envelope && new Date(shorterMeasurement.envelope.time);
  const measurementEndDate =
    shorterMeasurement?.envelope && new Date(shorterMeasurement.envelope.endTime);

  const billingType = getBillingType(verificationResponse);
  const { data: { currentQuota = 0, maxQuota = 0 } = {} } = useGlobalSWR(
    billingType === 'quota' &&
      verificationResponse &&
      fetchCollection('organization', verificationResponse[0].instrument.owner)
  );
  // Timelines validation
  useEffect(() => {
    if (canPlan && !timelines.length) {
      !nextButtonDisabledByPlanningScreen && setNextButtonDisabledByPlanningScreen(true);
      return;
    }

    const rangeOverlaps = (startA: Date, endA: Date, startB: Date, endB: Date) => {
      return (
        (startA <= startB && startB < endA) ||
        (startA < endB && endB <= endA) ||
        (startB < startA && endA < endB)
      );
    };

    const validatedTimelines = timelines.map((timeline) => ({
      start: timeline.start,
      end: timeline.end,
      hasOverlaps: timeline.overlaps,
    }));

    const hasOverlaps = timelines.reduce((acc, checkingTimeline, currentlyChecking) => {
      if (acc) return acc;

      const overlaps = timelines.some((checkedAgainstTimeline, currentlyCheckedAgainst) => {
        if (
          currentlyChecking === currentlyCheckedAgainst ||
          validatedTimelines[currentlyChecking].overlaps
        ) {
          return false;
        }
        return rangeOverlaps(
          checkingTimeline.start,
          checkingTimeline.end,
          checkedAgainstTimeline.start,
          checkedAgainstTimeline.end
        );
      });

      if (overlaps) {
        validatedTimelines[currentlyChecking].overlaps = true;
        timelines.forEach((timeline, index) => {
          if (
            index !== currentlyChecking &&
            rangeOverlaps(
              checkingTimeline.start,
              checkingTimeline.end,
              timeline.start,
              timeline.end
            )
          ) {
            validatedTimelines[index].overlaps = true;
          }
        });
      }

      return overlaps;
    }, false);

    !isEqual(timelines, validatedTimelines) && setTimelines(validatedTimelines);
    !hasOverlaps === timelinesHaveOverlaps && setTimelinesHaveOverlaps(hasOverlaps);
    nextButtonDisabledByPlanningScreen !== hasOverlaps &&
      setNextButtonDisabledByPlanningScreen(hasOverlaps);
  }, [
    canPlan,
    nextButtonDisabledByPlanningScreen,
    setNextButtonDisabledByPlanningScreen,
    setTimelines,
    timelines,
    timelinesHaveOverlaps,
  ]);

  const getTimelineHours = () => {
    if (!verificationResponse) return;

    return Math.ceil(
      canPlan
        ? timelines.reduce(
            (usedHours, timeline) =>
              usedHours +
              calculateHourDifferenceForBilling(
                new Date(
                  Math.max(
                    timeline.start.getTime(),
                    (typeof shorterMeasurement.envelope.time === 'string'
                      ? new Date(shorterMeasurement.envelope.time)
                      : shorterMeasurement.envelope.time
                    ).getTime()
                  )
                ),
                new Date(
                  Math.min(
                    timeline.end.getTime(),
                    (typeof shorterMeasurement.envelope.endTime === 'string'
                      ? new Date(shorterMeasurement.envelope.endTime)
                      : shorterMeasurement.envelope.time
                    ).getTime()
                  )
                )
              ),
            0
          )
        : verificationResponse.length
          ? calculateHourDifferenceForBilling(
              shorterMeasurement.envelope.time,
              shorterMeasurement.envelope.endTime
            )
          : 0
    );
  };

  useEffect(() => {
    if (billingType !== 'quota') return;

    const hours = getTimelineHours();
    if (!hours || maxQuota < currentQuota + hours) {
      setQuotaExceedError(
        t(`Measurement hours exceeded available quota that is ${maxQuota - currentQuota} hours`)
      );
      setNextButtonDisabledByPlanningScreen(true);
    } else {
      setQuotaExceedError(null);
      setNextButtonDisabledByPlanningScreen(false);
    }
  }, [
    nextButtonDisabledByPlanningScreen,
    setNextButtonDisabledByPlanningScreen,
    setQuotaExceedError,
    maxQuota,
    currentQuota,
    setTimelines,
    timelines,
  ]);

  const { t } = useTranslators();
  const getMeasurementCost = () => {
    if (!verificationResponse) return;

    if (billingType === 'flat-rate') return <T>No credits will be used.</T>;

    const hours = getTimelineHours();
    const postPaidCurrencyTranslated = t(verificationResponse[0].instrument.postpaidCurrency);
    return (
      <Fragment>
        <div style={{ display: 'inline-block', minWidth: 100 }}>
          <strong>
            <T>Billing Type:</T>
          </strong>
        </div>
        {billingType === 'postpaid' ? t('Postpaid') : t('Organization Quota')}
        <br />
        {billingType === 'postpaid' && (
          <Fragment>
            <div style={{ display: 'inline-block', minWidth: 100 }}>
              <strong>
                <T>Rate Per Hour:</T>
              </strong>
            </div>
            {`${verificationResponse[0].instrument.postpaidRatePerHour} ${postPaidCurrencyTranslated}`}
            <br />
          </Fragment>
        )}
        <div style={{ display: 'inline-block', minWidth: 100 }}>
          <strong>
            <T>Used Hours:</T>
          </strong>
        </div>
        {hours}
        <br />
        <div style={{ display: 'inline-block', minWidth: 100 }}>
          <strong>
            <T>Estimate:</T>
          </strong>
        </div>
        {billingType === 'postpaid'
          ? `${
              hours * verificationResponse[0].instrument.postpaidRatePerHour
            } ${postPaidCurrencyTranslated}`
          : `${hours} ${hours > 1 ? t('hours') : t('hour')} ${t('used up in organization quota.')}`}
      </Fragment>
    );
  };
  return (
    <div
      style={{
        display: 'flex',
        flexGrow: 1,
        alignItems: 'center',
        justifyContent: canPlan ? 'start' : 'center',
        flexDirection: 'column',
      }}
    >
      {verifyingEnvelopes ? (
        <LoadingSpinner
          loaderClassNameOverride={'loaderInModal'}
          loaderContent={'Running checks...'}
        />
      ) : canPlan ? (
        <div style={{ width: '100%', height: '100%' }}>
          <Header>
            <T>Plan Your Import</T>
          </Header>
          <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'top' }}>
            <div style={{ flexGrow: 1, flexBasis: 0 }}>
              <Header size={'small'}>
                <T>Measurement Time</T>
              </Header>
              <div style={{ display: 'inline-block', minWidth: 40 }}>
                <strong>
                  <T>Start:</T>
                </strong>
              </div>
              {formatDateReadable(measurementStartDate, locale, true, null, {
                timeZoneName: 'short',
              })}
              <br />
              <div style={{ display: 'inline-block', minWidth: 40 }}>
                <strong>
                  <T>End: </T>
                </strong>
              </div>
              {formatDateReadable(measurementEndDate, locale, true, null, {
                timeZoneName: 'short',
              })}
            </div>
            <div style={{ flexGrow: 1, flexBasis: 0 }}>
              <Header size={'small'}>
                <T>Measurement Cost</T>
              </Header>
              {getMeasurementCost()}
            </div>
          </div>

          {quotaExceedError && <ErrorMessage content={quotaExceedError} />}
          <Header>Timelines</Header>
          <TimelineList
            minDate={measurementStartDate}
            maxDate={measurementEndDate}
            timelines={timelines}
            updateTimelines={setTimelines}
          />
          <Header>Options</Header>
          <div
            style={{
              display: 'flex',
              justifyContent: 'center',
              alignItems: 'center',
              margin: '20px auto',
            }}
          >
            <Checkbox
              label={
                <label>
                  <strong style={{ fontSize: '1.1em' }}>{t('Import tracks.')}</strong>
                  <br />
                  {t(
                    'Importing tracks enables track display on the snapshot during re-counting but significantly extends import time.'
                  )}
                </label>
              }
              checked={importTracks}
              onChange={(event, data) => setImportTracks(data.checked)}
              toggle
            />
          </div>
        </div>
      ) : error ? (
        <Header>
          <T>Resolve the errors to continue.</T>
        </Header>
      ) : (
        <Fragment>
          {quotaExceedError && <ErrorMessage content={quotaExceedError} />}
          <Header>
            <T>You are ready to import. Click on the &quot;Continue&quot; button below.</T>
          </Header>
          <Segment>
            <Header size={'small'}>
              <T>Measurement Cost</T>
            </Header>
            {getMeasurementCost()}
          </Segment>
        </Fragment>
      )}
    </div>
  );
};

export default ImportPlanningScreen;
