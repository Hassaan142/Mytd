//@flow
import React, { memo, useEffect, useMemo, useState } from 'react';
import { useDispatch } from 'react-redux';
import { T, useTranslators } from 'lib/lioness';
import { Dropdown, Header, Segment } from 'semantic-ui-react';
import { push } from 'connected-react-router';
import * as actionCreators from 'modules/measurements/actionCreators';
import Navigation from './Navigation';
import LeftRight from 'modules/app/components/LeftRight';
import ComparisonChart from 'modules/measurements/components/ComparisonChart';
import MeasurementInfo from './MeasurementInfo';
import {
  VEHICLE_CLASSES,
  VEHICLE_CLASSES_READABLE,
  COLORS,
  VEHICLE_CLASSES_COUNTRY_FLAG_EUROPE,
  VEHICLE_CLASSES_COUNTRY_MAP,
} from 'lib/constants';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';
import get from 'lodash/get';
import { useParams } from 'react-router-dom';

const CompareMeasurementsScreen = () => {
  const [vehicleClass, setVehicleClass] = useState();
  const { t } = useTranslators();
  const dispatch = useDispatch();
  const { id1, id2, instrumentType } = useParams();
  const measurement1Entity = useGlobalSWR(actionCreators.getMeasurement(id1, instrumentType));
  const measurement2Entity = useGlobalSWR(actionCreators.getMeasurement(id2, instrumentType));
  const measurement1SitesEntity = useGlobalSWR(actionCreators.getMeasuringSitesForMeasurement(id1));
  const measurement2SitesEntity = useGlobalSWR(actionCreators.getMeasuringSitesForMeasurement(id2));
  const measurementData1Entity = useGlobalSWR(
    actionCreators.getMeasurementData(id1, instrumentType)
  );
  const measurementData2Entity = useGlobalSWR(
    actionCreators.getMeasurementData(id2, instrumentType)
  );

  const onGoBack = () => dispatch(push('/'));

  const dataSets = useMemo(
    () =>
      measurement1Entity.data &&
      measurement1Entity.data.dataSets &&
      measurement2Entity.data &&
      measurement2Entity.data.dataSets && [
        ...measurement1Entity.data.dataSets,
        ...measurement2Entity.data.dataSets,
      ],
    [measurement1Entity.data, measurement2Entity.data]
  );
  const vehicleClasses = useMemo(
    () =>
      dataSets && [
        ...new Set(
          Array.from(
            new Set(
              dataSets.flatMap((ds) =>
                get(ds, 'upload.configurationParsed.country', VEHICLE_CLASSES_COUNTRY_FLAG_EUROPE)
              )
            )
          ).reduce((result, value) => [...result, ...VEHICLE_CLASSES_COUNTRY_MAP[value]], [])
        ),
      ],
    [dataSets]
  );

  useEffect(() => {
    setVehicleClass('PASSENGER_CAR');
    vehicleClasses &&
      (vehicleClasses.includes('CAR') ? setVehicleClass('CAR') : setVehicleClass('PASSENGER_CAR'));
  }, [vehicleClasses, setVehicleClass]);

  const options = (vehicleClasses || VEHICLE_CLASSES).map((vc) => ({
    key: vc,
    value: vc,
    text: t(VEHICLE_CLASSES_READABLE[vc]),
  }));
  const titleMajor = t('Comparison: Vehicle amount');
  const titleSub = t(VEHICLE_CLASSES_READABLE[vehicleClass]);
  const colors = [COLORS[2], COLORS[4]];
  return (
    <div style={{ margin: 16 }}>
      <Header>
        <T>Comparison</T>
      </Header>
      <Navigation onGoBack={onGoBack} />
      <LeftRight>
        <LeftRight.Cell>
          <LoadingOrErrorWrapper swrEntity={measurement1Entity} showLoading={false}>
            <LoadingOrErrorWrapper swrEntity={measurement1SitesEntity} showLoading={false}>
              <MeasurementInfo
                isLoading={measurement1Entity.isLoading || measurement1SitesEntity.isLoading}
                measurement={measurement1Entity.data}
                measuringSite={measurement1SitesEntity.data ? measurement1SitesEntity.data[0] : {}}
                color={colors[0]}
              />
            </LoadingOrErrorWrapper>
          </LoadingOrErrorWrapper>
        </LeftRight.Cell>
        <LeftRight.Cell>
          <LoadingOrErrorWrapper swrEntity={measurement2Entity} showLoading={false}>
            <LoadingOrErrorWrapper swrEntity={measurement2SitesEntity} showLoading={false}>
              <MeasurementInfo
                isLoading={measurement2Entity.isLoading || measurement2SitesEntity.isLoading}
                measurement={measurement2Entity.data}
                measuringSite={measurement2SitesEntity.data ? measurement2SitesEntity.data[0] : {}}
                color={colors[1]}
              />
            </LoadingOrErrorWrapper>
          </LoadingOrErrorWrapper>
        </LeftRight.Cell>
      </LeftRight>
      <LoadingOrErrorWrapper swrEntity={measurementData1Entity} showLoading={false}>
        <LoadingOrErrorWrapper swrEntity={measurementData2Entity} showLoading={false}>
          <Segment>
            <ComparisonChart
              isLoading={measurementData1Entity.isLoading || measurementData2Entity.isLoading}
              colors={colors}
              title={titleMajor}
              onGoBack={onGoBack}
              data1={measurementData1Entity.data}
              data2={measurementData2Entity.data}
            />
          </Segment>
          <Segment>
            <Dropdown
              search
              selection
              options={options}
              defaultValue={vehicleClass}
              value={vehicleClass}
              onChange={(_, data) => setVehicleClass(data.value)}
            />
            <ComparisonChart
              isLoading={measurementData1Entity.isLoading || measurementData2Entity.isLoading}
              colors={colors}
              title={titleSub}
              onGoBack={onGoBack}
              vehicleClass={vehicleClass}
              data1={measurementData1Entity.data}
              data2={measurementData2Entity.data}
            />
          </Segment>
        </LoadingOrErrorWrapper>
      </LoadingOrErrorWrapper>
    </div>
  );
};

export default memo(CompareMeasurementsScreen);
