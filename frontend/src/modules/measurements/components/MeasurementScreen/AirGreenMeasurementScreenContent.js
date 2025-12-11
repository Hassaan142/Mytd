//@flow
import React, { useCallback, useRef, useState } from 'react';
import { Header, Segment, Sticky } from 'semantic-ui-react';
import { SWREntity } from 'lib/comms_v2/typeDefs';

import config from 'config';
import LeftRight from 'modules/app/components/LeftRight';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';
import MeasurementBaseData from 'modules/measurements/components/MeasurementBaseData';

import { ContentContainer } from './Styled';
import Navigation from './Navigation';
import MediaData from './MediaData';
import type { Measurement, MeasuringSite } from 'modules/measurements/typedefs';
import AirGreenGrafanaDashboard from 'modules/measurements/components/MeasurementScreen/AirGreenGrafanaDashboard';
import DateRangeSelection from 'modules/measurements/components/MeasurementScreen/DateRangeSelection';

type Props = {
  id: number,
  measurementEntity: SWREntity<Measurement>,
  measurement: Measurement,
  measuringSiteEntity: SWREntity<MeasuringSite>,
  measuringSite: MeasuringSite,
  onEditMeasurement: () => void,
  onEditMeasuringSite: number => void,
  onGoBack: () => void,
  location: {
    search: string,
  },
};

const AirGreenMeasurementScreenContent = (props: Props) => {
  const {
    measurementEntity,
    measurement,
    measuringSiteEntity,
    measuringSite,
    onEditMeasurement,
    onEditMeasuringSite,
    onGoBack,
  } = props;

  const stickyContextRef = useRef(null);
  const initialEndDate = new Date();
  const initialStartDate = initialEndDate;
  initialStartDate.setDate(initialStartDate.getDate() - 365);
  const [fromDate, setFromDate] = useState(initialStartDate);
  const [toDate, setToDate] = useState(initialEndDate);
  const [dateType, setDateType] = useState('year');

  const setDateRange = useCallback(
    (fromDate: Date, toDate: Date, dateType: string) => {
      setToDate(toDate);
      setFromDate(fromDate);
      setDateType(dateType);
    },
    [setFromDate, setToDate, setDateType]
  );

  return (
    <LoadingOrErrorWrapper swrEntity={measurementEntity} showLoading={false}>
      <LoadingOrErrorWrapper swrEntity={measuringSiteEntity} showLoading={false}>
        {!measurementEntity.isLoading && (
          <ContentContainer ref={stickyContextRef}>
            <Header>{measuringSite.name}</Header>
            <Navigation
              onEditMeasurement={onEditMeasurement}
              onEditMeasuringSite={() => onEditMeasuringSite(measuringSite.id)}
              onGoBack={onGoBack}
              isLoading={measurementEntity.isLoading}
            />
            <Sticky context={stickyContextRef} active={true}>
              <Segment style={{ marginBottom: 8 }}>
                <DateRangeSelection
                  isLoadingMeasurement={measurementEntity.isLoading}
                  fromDate={fromDate}
                  toDate={toDate}
                  dateType={dateType}
                  onSetDateRange={setDateRange}
                />
              </Segment>
            </Sticky>
            <LeftRight>
              <LeftRight.Cell width={5} style={{ minWidth: 220 }}>
                <MeasurementBaseData measurement={measurement} measuringSite={measuringSite} />
                <MediaData
                  measurement={measurement}
                  measuringSite={measuringSite}
                  mapConfig={config.map}
                  isLoadingMeasurement={measurementEntity.isLoading}
                  isLoadingMeasuringSite={measuringSiteEntity.isLoading}
                />
              </LeftRight.Cell>
              <LeftRight.Cell width={11}>
                <AirGreenGrafanaDashboard
                  serial={measurement.dataSets[0].measuringInstrumentSerial}
                  fromDate={fromDate}
                  toDate={toDate}
                  grafana={{
                    host: config.system.grafanaDashboardHost,
                    port: process.env.REACT_APP_GRAFANA_PORT,
                    dashboardUrlPath: process.env.REACT_APP_GRAFANA_DASHBOARD_URL_PATH,
                    orgId: process.env.REACT_APP_GRAFANA_DASHBOARD_ORGA_ID,
                  }}
                />
              </LeftRight.Cell>
            </LeftRight>
          </ContentContainer>
        )}
      </LoadingOrErrorWrapper>
    </LoadingOrErrorWrapper>
  );
};

export default AirGreenMeasurementScreenContent;
