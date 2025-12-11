//@flow
import { push } from 'connected-react-router';
import { useCrudResponseToasts } from 'modules/app/hooks/crud';
import * as actionCreators from 'modules/measurements/actionCreators';
import { duplicateMeasurementAction, getArgosFile } from 'modules/measurements/actionCreators';
import { getConfiguration } from 'modules/auth/actionCreators';
import React, { Fragment, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useToasts } from 'react-toast-notifications';
import { useDispatch } from 'react-redux';
import { Button, Grid, Header, Modal, Segment, Sticky } from 'semantic-ui-react';
import Highcharts from 'highcharts';
import { HighchartsProvider } from 'react-jsx-highcharts';
import { apiClient } from 'store';
import {
  COLORS,
  NON_VEHICLE_CLASSES,
  ObjectClasses,
  ONLY_VEHICLE_CLASSES,
  VEHICLE_CLASSES,
  VEHICLE_CLASSES_COUNTRY_FLAG_EUROPE,
  VEHICLE_CLASSES_COUNTRY_MAP,
  VEHICLE_CLASSES_READABLE,
} from 'lib/constants';
import { useGlobalAction } from 'lib/comms_v2/nonGetActions';
import { SWREntity } from 'lib/comms_v2/typeDefs';
import { T, useTranslators } from 'lib/lioness';
import config from 'config';
import {
  filtersToString,
  getEdgesForVehicleClasses,
  stringToFilters,
} from 'modules/measurements/util';
import LeftRight from 'modules/app/components/LeftRight';
import CrossingChart from 'modules/measurements/components/CrossingChart';
import TimeVehiclesChart from 'modules/measurements/components/TimeVehiclesChart';
import SpeedChart from 'modules/measurements/components/SpeedChart';
import VehicleClassDistributionChart from 'modules/measurements/components/VehicleClassDistributionChart';
import MeasurementBaseData from 'modules/measurements/components/MeasurementBaseData';
import UploadData from 'modules/measurements/components/MeasurementScreen/UploadData';
import { useDecodedJwtToken } from 'modules/app/components/Root';

import { useFilterService } from './filterService';
import { ContentContainer } from './Styled';
import FilterBox from './FilterBox';
import ChartOverlay from './ChartOverlay';
import Navigation from './Navigation';
import MediaData from './MediaData';
import PeakHours from './PeakHours';
import type {
  ArgosMeasurement,
  Measurement,
  MeasurementData,
  MeasurementDataGetFilters,
  MeasuringSite,
  PedestrianStationDataPoint,
} from 'modules/measurements/typedefs';
import DuplicateDialog from 'modules/map/components/MapScreen/DuplicateDialog';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';
import get from 'lodash/get';
import NearNeighborChart from 'modules/measurements/components/CrossingChartWrappers/NearNeighborChart';

type Props = {
  id: number,
  measurementEntity: SWREntity<Measurement>,
  measurement: ArgosMeasurement | Measurement,
  measuringSiteEntity: SWREntity<MeasuringSite>,
  measuringSite: MeasuringSite,
  onEditMeasurement: () => void,
  onEditMeasuringSite: (number) => void,
  onGoBack: () => void,
  location: {
    search: string,
  },
};

const ArgosMeasurementScreenContent = (props: Props) => {
  const {
    id,
    measurementEntity,
    measurement,
    measuringSiteEntity,
    measuringSite,
    onEditMeasurement,
    onEditMeasuringSite,
    onGoBack,
    location,
  } = props;

  const tokenDecoded = useDecodedJwtToken();
  const isSuperuser = tokenDecoded.isSuperuser;
  const dispatch = useDispatch();
  const stickyContextRef = useRef(null);
  const addToast = useToasts().addToast;
  const { t } = useTranslators();

  const [addCrudSuccessToast, addCrudErrorToast] = useCrudResponseToasts(addToast);
  const [zoomCrossingChart, setZoomCrossingChart] = useState(false);
  const [activeCrossingChart, setActiveCrossingChart] = useState(ObjectClasses.MOTOR_VEHICLE);
  const [duplicateDialogOpen, setDuplicateDialogOpen] = useState(false);
  const [initURLFiltersExist, setInitURLFiltersExist] = useState(true);
  const toggleDuplicateDialog = useCallback(
    () => setDuplicateDialogOpen(!duplicateDialogOpen),
    [duplicateDialogOpen]
  );
  const filters = useMemo(() => stringToFilters(location.search), [location.search]);
  const onSetFilters = (filters: MeasurementDataGetFilters) => {
    dispatch(push({ ...location, search: `?${filtersToString(filters)}` }));
  };
  const filterService = useFilterService(
    {
      ...filters,
      vehicleClasses: filters.vehicleClasses || VEHICLE_CLASSES,
    },
    onSetFilters
  );
  const vehicleClasses = useMemo(
    () =>
      measurement.dataSets &&
      Array.from(
        new Set(
          measurement.dataSets.flatMap((ds) =>
            get(ds, 'country', VEHICLE_CLASSES_COUNTRY_FLAG_EUROPE)
          )
        )
      ).reduce((result, value) => {
        return [...result, ...VEHICLE_CLASSES_COUNTRY_MAP[value]];
      }, []),
    [measurement.dataSets]
  );

  const configurationEntity = useGlobalSWR(getConfiguration());
  const configuration = configurationEntity.data || {};

  const measurementDataEntity = useGlobalSWR(
    actionCreators.getMeasurementDataDetailed(id, 'argos', filters)
  );
  const measurementData: MeasurementData = measurementDataEntity.data || {};
  const directions = measurement.directions;
  const speed = measurement.dataIsSpeedMeasured;

  const performDuplication = useGlobalAction(duplicateMeasurementAction);

  const pedestrianStationsDataEntity = useGlobalSWR(
    actionCreators.getIntermediatePedestrianStations(id, 'argos', {
      start: filters.start,
      end: filters.end,
    })
  );
  const pedestrianStationsData: PedestrianStationDataPoint[] = useMemo(
    () => pedestrianStationsDataEntity.data || [],
    [pedestrianStationsDataEntity.data]
  );

  const duplicateMeasurement = async (measurementId, organization) => {
    performDuplication(measurementId, { owner: organization })
      .then(() => {
        toggleDuplicateDialog();
        addCrudSuccessToast(
          <T message="Measurement ({{ name }}) duplicated." name={measuringSite.name} />
        );
      })
      .catch((response) => {
        toggleDuplicateDialog();
        addCrudErrorToast(
          response,
          <T message="Measurement ({{ name }}) was not duplicated." name={measuringSite.name} />
        );
      });
  };

  const onCreateReport = () => dispatch(push(`/measurements/argos/${id}/create-report`));
  const [isLoadingCsv, setIsLoadingCsv] = useState(false);
  const onCsvExport = async (variant: string = 'default') => {
    setIsLoadingCsv(true);
    const response = await apiClient.get(
      `/measuring/measurements/${id}/${variant === 'default' ? '' : variant + '-'}csv-export/`,
      { params: filters }
    );
    setIsLoadingCsv(false);
    window.location.href = response.fileUrl;
  };

  const [isLoadingArgos, setIsLoadingArgos] = useState(false);

  const downloadArgosFile = useGlobalAction(getArgosFile);
  const onFinalArgosExport = async () => {
    setIsLoadingArgos(true);
    downloadArgosFile(measurement.id, measurement.instrumentType)
      .then((data) => {
        window.location.href = data.fileUrl;
      })
      .catch((error) => console.error('Error downloading Argos:', error))
      .finally(() => setIsLoadingArgos(false));
  };

  const onChangeVehicleClasses = (_, data: { value: Array<*> }) =>
    data.value.length >= 1 && !!filterService && filterService.setVehicleClasses(data.value);

  const redirectToMeasurementEdit =
    measurement.id &&
    !measurementEntity.isLoading &&
    (!measurement.isMergeValid || !measurement.directionsValid || measurement.dataIsStale);

  useEffect(() => {
    if (!Object.keys(filters).length) {
      setInitURLFiltersExist(false);
    }
  }, []);

  useEffect(() => {
    redirectToMeasurementEdit && dispatch(push(`/measurements/argos/${measurement.id}/edit`));
    if (!initURLFiltersExist) {
      !redirectToMeasurementEdit &&
        vehicleClasses &&
        filterService.setVehicleClasses(vehicleClasses);
    }
  }, [
    initURLFiltersExist,
    vehicleClasses,
    filterService,
    redirectToMeasurementEdit,
    measurement.id,
    dispatch,
  ]);

  const pedestriansCount = measurementData && get(measurementData, 'pedestrians.total.amount', 0);
  const bicyclesCount = measurementData && get(measurementData, 'bicycles.total.amount', 0);
  const vehiclesCount =
    measurementData &&
    get(measurementData, 'vehicles.total.amount', 0) - pedestriansCount - bicyclesCount;
  const gridColumnProps = {
    tablet: 16,
    computer: 8,
  };

  return (
    <LoadingOrErrorWrapper swrEntity={configurationEntity} showLoading={false}>
      <LoadingOrErrorWrapper swrEntity={measurementEntity} showLoading={true}>
        <LoadingOrErrorWrapper swrEntity={measurementDataEntity} showLoading={false}>
          <LoadingOrErrorWrapper swrEntity={measuringSiteEntity} showLoading={false}>
            {!measurementEntity.isLoading && (
              <ContentContainer ref={stickyContextRef} className={'argosMeasurementScreenContent'}>
                <ChartOverlay
                  isOpen={zoomCrossingChart}
                  measurement={measurement}
                  measurementData={measurementData}
                  onClose={() => setZoomCrossingChart(false)}
                  chartClass={activeCrossingChart}
                />
                <Header>{measuringSite.name}</Header>
                <Navigation
                  onEditMeasurement={onEditMeasurement}
                  onDuplicateMeasurement={() => setDuplicateDialogOpen(true)}
                  onEditMeasuringSite={() => onEditMeasuringSite(measuringSite.id)}
                  onCreateReport={onCreateReport}
                  onCsvExport={onCsvExport}
                  onGoBack={onGoBack}
                  isLoading={measurementEntity.isLoading}
                  isLoadingCsv={isLoadingCsv}
                />
                <Sticky context={stickyContextRef} active={true}>
                  <Segment style={{ marginBottom: 8 }}>
                    <FilterBox
                      filters={filterService.filters}
                      vehicleClasses={vehicleClasses}
                      onChangeVehicleClasses={onChangeVehicleClasses}
                      configuration={configuration}
                      isLoadingConfiguration={configurationEntity.isLoading}
                    />
                  </Segment>
                </Sticky>
                {duplicateDialogOpen && (
                  <DuplicateDialog
                    onClose={toggleDuplicateDialog}
                    onDuplicate={(id: number, organization) =>
                      duplicateMeasurement(measurement.id, organization)
                    }
                    record={measurement}
                  />
                )}
                <LeftRight>
                  <LeftRight.Cell width={5} style={{ minWidth: 220 }}>
                    <MeasurementBaseData measurement={measurement} measuringSite={measuringSite} />
                    <MediaData
                      measurement={measurement}
                      configuration={configuration}
                      measurementData={measurementData || {}}
                      filters={filterService.filters}
                      measuringSite={measuringSite}
                      mapConfig={config.map}
                      isLoadingMeasurement={measurementEntity.isLoading}
                      isLoadingMeasurementData={measurementDataEntity.isLoading}
                      isLoadingMeasuringSite={measuringSiteEntity.isLoading}
                      speedMetric={configuration && configuration.speedMetric}
                      vehicleClasses={vehicleClasses}
                    />
                    {isSuperuser && (
                      <UploadData
                        measurement={measurement}
                        loadingArgos={isLoadingArgos}
                        onArgosExport={onFinalArgosExport}
                      />
                    )}
                  </LeftRight.Cell>
                  <LeftRight.Cell width={11}>
                    <HighchartsProvider Highcharts={Highcharts}>
                      <Segment>
                        <TimeVehiclesChart
                          vehicleClasses={(vehicleClasses || []).filter(
                            (vc) => !NON_VEHICLE_CLASSES.includes(vc)
                          )}
                          measurementData={measurementData.vehicles || {}}
                          configuration={configuration}
                          isLoadingMeasurementData={measurementDataEntity.isLoading}
                          onChangeTimeInterval={(min, max) =>
                            filterService && filterService.setValues({ start: min, end: max })
                          }
                          onUnsetTimeInterval={() =>
                            filterService && filterService.setValues({}, ['start', 'end'])
                          }
                          filters={filterService.filters}
                          chartTitle={t('Measurement (Vehicles)')}
                          showPopup={true}
                        />
                        {!!bicyclesCount && (
                          <TimeVehiclesChart
                            vehicleClasses={(vehicleClasses || []).filter(
                              (vc) => vc === ObjectClasses.BICYCLE
                            )}
                            measurementData={measurementData.bicycles || {}}
                            configuration={configuration}
                            isLoadingMeasurementData={measurementDataEntity.isLoading}
                            onChangeTimeInterval={(min, max) =>
                              filterService && filterService.setValues({ start: min, end: max })
                            }
                            onUnsetTimeInterval={() =>
                              filterService && filterService.setValues({}, ['start', 'end'])
                            }
                            filters={filterService.filters}
                            chartTitle={t('Measurement (Bicycles)')}
                            showPopup={true}
                            chartHeight={200}
                          />
                        )}
                        {measurement.directionsPedestriansCls &&
                          !!measurement.directionsPedestriansCls.length && (
                            <TimeVehiclesChart
                              vehicleClasses={(vehicleClasses || []).filter(
                                (vc) => vc === ObjectClasses.PEDESTRIAN
                              )}
                              measurementData={measurementData.pedestrians || {}}
                              configuration={configuration}
                              isLoadingMeasurementData={measurementDataEntity.isLoading}
                              onChangeTimeInterval={(min, max) =>
                                filterService && filterService.setValues({ start: min, end: max })
                              }
                              onUnsetTimeInterval={() =>
                                filterService && filterService.setValues({}, ['start', 'end'])
                              }
                              filters={filterService.filters}
                              chartTitle={t('Measurement (Pedestrians)')}
                              chartHeight={200}
                              showPopup={false}
                            />
                          )}
                      </Segment>
                      {speed && directions.length === 2 && (
                        <Fragment>
                          <Segment>
                            <SpeedChart
                              color={COLORS[0]}
                              measurementData={measurementData.vehicles || {}}
                              vehicleClasses={ONLY_VEHICLE_CLASSES}
                              isLoadingMeasurementData={measurementDataEntity.isLoading}
                              from={directions[0]}
                              to={directions[1]}
                              speedMetric={configuration && configuration.speedMetric}
                              chartTitle={`${
                                measurement && measurement.directionNames[directions[0]]
                              } ➔ ${
                                measurement && measurement.directionNames[directions[1]]
                              } (${t('Vehicles')})`}
                            />
                          </Segment>
                          <Segment>
                            <SpeedChart
                              color={COLORS[0]}
                              measurementData={measurementData.vehicles || {}}
                              vehicleClasses={ONLY_VEHICLE_CLASSES}
                              isLoadingMeasurementData={measurementDataEntity.isLoading}
                              from={directions[1]}
                              to={directions[0]}
                              speedMetric={configuration && configuration.speedMetric}
                              chartTitle={`${
                                measurement && measurement.directionNames[directions[1]]
                              } ➔ ${
                                measurement && measurement.directionNames[directions[0]]
                              } (${t('Vehicles')})`}
                            />
                          </Segment>
                          {!!bicyclesCount && (
                            <>
                              <Segment>
                                <SpeedChart
                                  color={COLORS[0]}
                                  measurementData={measurementData.bicycles || {}}
                                  vehicleClasses={[ObjectClasses.BICYCLE]}
                                  isLoadingMeasurementData={measurementDataEntity.isLoading}
                                  from={directions[0]}
                                  to={directions[1]}
                                  speedMetric={configuration && configuration.speedMetric}
                                  chartTitle={`${
                                    measurement && measurement.directionNames[directions[0]]
                                  } ➔ ${
                                    measurement && measurement.directionNames[directions[1]]
                                  } (${t('Bicycles')})`}
                                />
                              </Segment>
                              <Segment>
                                <SpeedChart
                                  color={COLORS[0]}
                                  measurementData={measurementData.bicycles || {}}
                                  vehicleClasses={[ObjectClasses.BICYCLE]}
                                  isLoadingMeasurementData={measurementDataEntity.isLoading}
                                  from={directions[1]}
                                  to={directions[0]}
                                  speedMetric={configuration && configuration.speedMetric}
                                  chartTitle={`${
                                    measurement && measurement.directionNames[directions[1]]
                                  } ➔ ${
                                    measurement && measurement.directionNames[directions[0]]
                                  } (${t('Bicycles')})`}
                                />
                              </Segment>
                            </>
                          )}
                        </Fragment>
                      )}
                      <Grid className={'chartsGrid'}>
                        <Grid.Row columns={2}>
                          <Grid.Column {...gridColumnProps}>
                            <Segment className={'chartSegment'}>
                              <CrossingChart
                                edgesData={getEdgesForVehicleClasses(
                                  ONLY_VEHICLE_CLASSES,
                                  get(measurementData, 'vehicles.edges', {})
                                )}
                                directions={measurement && measurement.directions}
                                directionNames={measurement && measurement.directionNames}
                                isLoadingMeasurementData={measurementDataEntity.isLoading}
                                crossingChartTitle={t('Vehicles Crossing chart')}
                                size="100%"
                              />
                              {!!measurementData &&
                                !measurementDataEntity.isLoading &&
                                vehiclesCount > 0 && (
                                  <Segment basic textAlign="right">
                                    <Button
                                      icon="zoom"
                                      onClick={() => {
                                        setActiveCrossingChart(ObjectClasses.MOTOR_VEHICLE);
                                        setZoomCrossingChart(true);
                                      }}
                                    />
                                  </Segment>
                                )}
                            </Segment>
                          </Grid.Column>
                          <Grid.Column {...gridColumnProps}>
                            {!!filterService.filters.vehicleClasses.filter((vc) =>
                              VEHICLE_CLASSES.includes(vc)
                            ).length && (
                              <Segment className={'chartSegment'}>
                                <VehicleClassDistributionChart
                                  title={t('Vehicle classes')}
                                  measurementData={measurementData || {}}
                                  isLoadingMeasurementData={measurementDataEntity.isLoading}
                                  vehicleClasses={filterService.filters.vehicleClasses || []}
                                  vehicleClassNames={VEHICLE_CLASSES.reduce(
                                    (acc, vc) => ({
                                      ...acc,
                                      [vc]: t(VEHICLE_CLASSES_READABLE[vc]),
                                    }),
                                    {}
                                  )}
                                />
                              </Segment>
                            )}
                          </Grid.Column>
                        </Grid.Row>
                        <Grid.Row columns={2}>
                          <Grid.Column {...gridColumnProps}>
                            {!!pedestriansCount && (
                              <Segment className={'chartSegment'}>
                                <CrossingChart
                                  edgesData={getEdgesForVehicleClasses(
                                    [ObjectClasses.PEDESTRIAN],
                                    get(measurementData, 'pedestrians.edges', {})
                                  )}
                                  directions={measurement && measurement.directionsPedestriansCls}
                                  directionNames={
                                    measurement && measurement.directionNamesPedestriansCls
                                  }
                                  isLoadingMeasurementData={measurementDataEntity.isLoading}
                                  size="100%"
                                  crossingChartTitle={t('Pedestrian Route Chart')}
                                  pedestrianStationsData={pedestrianStationsData}
                                  showIntermediateStationsData={true}
                                />
                                {!!measurementData &&
                                  !measurementDataEntity.isLoading &&
                                  pedestriansCount > 0 && (
                                    <Segment basic textAlign="right">
                                      <Button
                                        icon="zoom"
                                        onClick={() => {
                                          setActiveCrossingChart(ObjectClasses.PEDESTRIAN);
                                          setZoomCrossingChart(true);
                                        }}
                                      />
                                    </Segment>
                                  )}
                              </Segment>
                            )}
                          </Grid.Column>
                          <Grid.Column {...gridColumnProps}>
                            {!!pedestriansCount &&
                              measurement.directionsPedestriansCls.length > 2 &&
                              measurement.pedestriansPolygonsNeighborMap && (
                                <Segment className={'chartSegment'}>
                                  <NearNeighborChart
                                    edgesData={getEdgesForVehicleClasses(
                                      [ObjectClasses.PEDESTRIAN],
                                      get(measurementData, 'pedestrians.edges', {})
                                    )}
                                    measurement={measurement}
                                    spaciousSide={'left'}
                                    pedestrianStationsData={pedestrianStationsData}
                                  />
                                </Segment>
                              )}
                          </Grid.Column>
                        </Grid.Row>
                        <Grid.Row columns={2}>
                          <Grid.Column {...gridColumnProps}>
                            {!!bicyclesCount && (
                              <Segment className={'chartSegment'}>
                                <CrossingChart
                                  edgesData={getEdgesForVehicleClasses(
                                    [ObjectClasses.BICYCLE],
                                    get(measurementData, 'bicycles.edges', {})
                                  )}
                                  directions={measurement && measurement.directions}
                                  directionNames={measurement && measurement.directionNames}
                                  isLoadingMeasurementData={measurementDataEntity.isLoading}
                                  size="100%"
                                  crossingChartTitle={t('Bicycles Crossing chart')}
                                />
                                {!!measurementData &&
                                  !measurementDataEntity.isLoading &&
                                  bicyclesCount > 0 && (
                                    <Segment basic textAlign="right">
                                      <Button
                                        icon="zoom"
                                        onClick={() => {
                                          setActiveCrossingChart(ObjectClasses.BICYCLE);
                                          setZoomCrossingChart(true);
                                        }}
                                      />
                                    </Segment>
                                  )}
                              </Segment>
                            )}
                          </Grid.Column>
                          <Grid.Column {...gridColumnProps}>
                            {!!filterService.filters.vehicleClasses.filter(
                              (vc) => (configuration.vehicleGroups || {})[vc]
                            ).length && (
                              <Segment className={'chartSegment'}>
                                <VehicleClassDistributionChart
                                  title={t('Vehicle groups')}
                                  measurementData={measurementData || {}}
                                  isLoadingMeasurementData={measurementDataEntity.isLoading}
                                  vehicleClasses={filterService.filters.vehicleClasses || []}
                                  vehicleClassNames={Object.entries(
                                    configuration.vehicleGroups || {}
                                  ).reduce(
                                    (acc, [id, vg]) => ({
                                      ...acc,
                                      [id]: vg.name,
                                    }),
                                    {}
                                  )}
                                />
                              </Segment>
                            )}
                          </Grid.Column>
                        </Grid.Row>
                        <Grid.Column tablet={16} computer={16}>
                          <Segment>
                            <PeakHours
                              measurementData={measurementData.vehicles || {}}
                              isLoadingMeasurementData={measurementDataEntity.isLoading}
                            />
                          </Segment>
                        </Grid.Column>
                      </Grid>
                    </HighchartsProvider>
                  </LeftRight.Cell>
                </LeftRight>
              </ContentContainer>
            )}
          </LoadingOrErrorWrapper>
        </LoadingOrErrorWrapper>
      </LoadingOrErrorWrapper>
    </LoadingOrErrorWrapper>
  );
};

export default ArgosMeasurementScreenContent;
