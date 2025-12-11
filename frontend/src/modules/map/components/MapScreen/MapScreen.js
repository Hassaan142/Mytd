//@flow
import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useDispatch } from 'react-redux';
import useGeolocation from 'react-hook-geolocation';
import { T } from 'lib/lioness';
import { Button, Divider, Icon, Message, Segment } from 'semantic-ui-react';
import { push } from 'connected-react-router';
import isEqual from 'lodash/isEqual';
import config from 'config';

import LoadingSpinner from 'modules/app/components/LoadingSpinner';
import { BiggerThanMobile } from 'modules/app/components/MediaQuery';
import * as actionCreators from 'modules/measurements/actionCreators';
import * as customerActionCreators from 'modules/customers/actionCreators';
import {
  convertToCoordinates,
  filterMeasurements,
  filtersToString,
  getMeasuringSiteForMeasurementId,
  stringToFilters,
} from 'modules/map/util';
import MeasuringSiteMap from './Map';
import MeasurementsTable from './MeasurementsTable';
import { LeftContainer, LeftContent, MainContainer, RightContainer } from './Styled';
import FilterBox from './FilterBox';
import { getMapProps } from './util';
import { useFilterService } from './filterService';
import type { MapFilters } from 'modules/map/typedefs';
import type { Measurement } from 'modules/measurements/typedefs';
import './styles.css';
import { useCrudResponseToasts } from 'modules/app/hooks/crud';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';
import { useGlobalAction } from 'lib/comms_v2/nonGetActions';
import { apiClient } from 'store';
import { useToasts } from 'react-toast-notifications';
import { useLocation } from 'react-router-dom';
import { useDecodedJwtToken } from 'modules/app/components/Root';
import MeasurementLazyLoader from './MeasurementLazyLoader';
import { dateToUtc } from 'i18n/util';
import type { DropdownValue } from 'modules/map/components/Geocoder';
import { ZoomAnimEvent } from 'leaflet';
import { DragEndEvent } from 'leaflet';
import { ZoomAnimEventHandlerFn } from 'leaflet';
import { DragEndEventHandlerFn } from 'leaflet';

type Props = {
  history: any,
};

type PaginationState = {
  measurements: Measurement[],
  page: number,
};

// TODO: QA Refactor, variable declarations should be at the top to keep a readable structure
const MapScreen = (props: Props) => {
  const { history } = props;
  const dispatch = useDispatch();
  const location = useLocation();
  const query = new URLSearchParams(location.search);
  const measuringSiteParam = query.get('measuringSite');
  const addToast = useToasts().addToast;
  const tokenDecoded = useDecodedJwtToken();
  const isSuperuser = tokenDecoded.isSuperuser;
  const [addCrudSuccessToast, addCrudErrorToast] = useCrudResponseToasts(addToast);
  const deleteMeasurement = useGlobalAction(actionCreators.deleteMeasurement);
  const onEditMeasurement = useCallback(
    (id: number, instrumentType: string) =>
      dispatch(push(`measurements/${instrumentType}/${id}/edit`)),
    [dispatch]
  );

  const onCreateMeasuringSite = () => dispatch(push(`measuring-sites/new`));
  const onEditMeasuringSite = useCallback(
    (id: number) => dispatch(push(`measuring-sites/${id}/`)),
    [dispatch]
  );
  const onDuplicateMeasuringSite = useCallback(
    async (measurementId: number, organization) => {
      apiClient
        .post(`/measuring/measuring-sites/${measurementId}/duplicate/`, {
          data: { owner: organization },
        })
        .then((response) => {
          addCrudSuccessToast(
            <T message="Measuring site ({{ name }}) duplicated." name={response.name} />
          );
        })
        .catch((response) => {
          addCrudErrorToast(response, null, <T message="Measuring site was not duplicated." />);
        });
    },
    [addCrudSuccessToast, addCrudErrorToast]
  );

  const onCompareMeasuringSites = (id1: number, id2: number) =>
    dispatch(push(`/compare-measuring-sites/${id1}/${id2}`));
  const onGotoMeasurement = useCallback(
    (id: number, instrumentType: string, alreadyExisted: boolean) =>
      dispatch(
        push({
          pathname: `measurements/${instrumentType}/${id}`,
          state: { alreadyExisted: alreadyExisted },
        })
      ),
    [dispatch]
  );
  const onSetFilters = (filters: MapFilters) =>
    dispatch(push({ ...location, search: `?${filtersToString(filters)}` }));

  const limit = 50;
  const [orderingExpression, setOrderingExpression] = useState(null);
  const [offset, setOffset] = useState(0);
  const [dateRangeFilter, setDateRangeFilter] = useState({});
  const [paginationState: PaginationState, setPaginationState] = useState({
    measurements: [],
    page: 2,
  });
  const [selectedOrganization, setSelectedOrganization] = useState(null);
  const measurementsEntity = useGlobalSWR(
    actionCreators.getMeasurements({
      limit,
      offset,
      ordering: orderingExpression,
      ...(measuringSiteParam ? { measuringSite: measuringSiteParam } : {}),
      ...(selectedOrganization ? { owner: selectedOrganization } : {}),
      ...(dateRangeFilter ?? {}),
    })
  );
  const { results: measurements, count }: { results: Measurement[], count: number } = useMemo(
    () => measurementsEntity?.data ?? { count: 0 },
    [measurementsEntity?.data]
  );
  const mutateMeasurementsEntity = measurementsEntity.mutate;
  const measuringSitesEntity = useGlobalSWR(actionCreators.getMeasuringSites());

  const organizationCollectionEntity = useGlobalSWR(
    isSuperuser
      ? customerActionCreators.getOrganizations(undefined, { fields: 'name,key,id' })
      : null
  );
  const [addressResults, setAddressResults] = useState<DropdownValue>([]);
  const clearAddressResults = useCallback(() => setAddressResults([]), []);
  const [browserLocation, setBrowserLocation] = useState<Coordinates>(null);
  const [isBrowserLocationSet, setIsBrowserLocationSet] = useState<Coordinates>(null);
  const [highlightedMeasuringSites, setHighlightedMeasuringSites] = useState<[]>([]);
  const filteredMeasurements = useRef<Measurement[]>(null);

  const onDeleteMeasurement = useCallback(
    (id: number, instrumentType: string) =>
      deleteMeasurement(id, instrumentType, false).then(() => {
        addCrudSuccessToast(<T message="Measurement has been deleted." />);
        mutateMeasurementsEntity();
        resetPaginator();
      }),
    [addCrudSuccessToast, deleteMeasurement, mutateMeasurementsEntity]
  );

  const resetPaginator = () => {
    setPaginationState({
      measurements: [],
      page: 2,
    });
    setOffset(0);
    filteredMeasurements.current = null;
  };

  const setDateRange = (from, to) => {
    const dateAfter = from ? dateToUtc(from) : '';
    const dateBefore = to ? dateToUtc(to) : '';
    setDateRangeFilter({ dateAfter, dateBefore });
  };

  const checkMorePages = () => {
    return paginationState.page <= Math.ceil(count / limit);
  };

  const filters = useMemo(() => stringToFilters(location.search), [location.search]);
  const filterService = useFilterService(filters, onSetFilters);
  const g = useGeolocation();
  useEffect(() => {
    if (
      (!isBrowserLocationSet ||
        browserLocation.longitude !== g.longitude ||
        browserLocation.latitude !== g.latitude) &&
      g.longitude &&
      g.latitude
    ) {
      setBrowserLocation({
        latitude: g.latitude,
        longitude: g.longitude,
      });
      !isBrowserLocationSet && setIsBrowserLocationSet(true);
    }
  }, [isBrowserLocationSet, g.latitude, g.longitude, browserLocation]);

  useEffect(() => {
    filterService.setValues(filters, [], false);
  }, [filterService, filters]);

  useEffect(() => {
    resetPaginator();
  }, [dateRangeFilter, orderingExpression, measuringSiteParam, selectedOrganization]);

  useEffect(() => {
    if (measurementsEntity.isLoading) return;
    if (measurements) {
      setPaginationState((prevState: PaginationState) => {
        // Note: I suspect that this might become too expensive when we have thousands of measurements.
        // Hopefully not going to be an issue too much since we would not be lazy-loading thousands of
        // measurements too often anyway. There is also the edge case where deleted measurements will
        // not be removed from the state once revalidation is complete.
        // A better solution might be to implement a "hasRevalidatedStaleData" flag in our useGlobalSWR hook
        // that would let components deal with revalidations more robustly. This flag would be raised if the
        // now-existing data was previously being revalidated.
        let newMeasurements = prevState.measurements;
        if (newMeasurements?.length) {
          const existingMeasurementIds: { [id: number]: number } = Object.fromEntries(
            prevState.measurements.map((m, index) => [m.id, index])
          );
          measurements.forEach((measurement) => {
            const existingMeasurementIndex = existingMeasurementIds[measurement.id];

            if (typeof existingMeasurementIndex === 'number')
              newMeasurements[existingMeasurementIndex] = measurement;
            else newMeasurements.push(measurement);
          });
        } else {
          newMeasurements = measurements;
        }

        // Avoid using `...` here to stop excessive data copying
        return {
          page: prevState.page,
          measurements: newMeasurements,
        };
      });
    }
  }, [measurements, measurementsEntity.isLoading]);

  useEffect(() => {
    const sites = (filters.markedMeasurements || []).map(
      (measurementId) =>
        (
          getMeasuringSiteForMeasurementId(
            measurementId,
            measurements,
            measuringSitesEntity.data
          ) || {}
        ).id
    );
    setHighlightedMeasuringSites(sites);
  }, [filters, measurements, measuringSitesEntity.data]);

  useEffect(() => {
    if (measurementsEntity.isLoading || measuringSitesEntity.isLoading) {
      return;
    }
    const filteredMeasurementsNew = filterMeasurements(
      measurements || [],
      measuringSitesEntity.data || [],
      filters
    ).filter((m) => Boolean(m));
    if (!isEqual(filteredMeasurements.current, filteredMeasurementsNew)) {
      filteredMeasurements.current = filteredMeasurementsNew;
    }
  }, [
    filters,
    measurements,
    measurementsEntity.isLoading,
    measuringSitesEntity.data,
    measuringSitesEntity.isLoading,
  ]);

  const addMarkedMeasurement = useCallback(
    (measurementId: number) => {
      filterService.addMarkedMeasurement(measurementId);
    },
    [filterService]
  );

  const removeMarkedMeasurement = useCallback(
    (measurementId: number) => {
      filterService.removeMarkedMeasurement(measurementId);
    },
    [filterService]
  );

  const hoverMeasurementRow = useCallback(
    (measurement: Measurement) => {
      const measuringSite = measuringSitesEntity.data.find(
        (s) => s.url === measurement.measuringSite
      );

      if (measuringSite)
        setHighlightedMeasuringSites((previousState) => {
          return Array.from(new Set([...previousState, measuringSite.id]));
        });
    },
    [setHighlightedMeasuringSites, measuringSitesEntity.data]
  );

  const exitMeasurementRow = useCallback(
    (measurement: Measurement) => {
      const measuringSite = measuringSitesEntity.data.find(
        (s) => s.url === measurement.measuringSite
      );
      const markedMeasuringSites = (filterService.getFilters().markedMeasurements || []).map(
        (id) =>
          (getMeasuringSiteForMeasurementId(id, measurements, measuringSitesEntity.data) || {}).id
      );

      if (measuringSite && !markedMeasuringSites.includes(measuringSite.id)) {
        setHighlightedMeasuringSites((previousState) => {
          return [...previousState.filter((m) => m !== measuringSite.id)];
        });
      }
    },
    [measuringSitesEntity.data, filterService, measurements, setHighlightedMeasuringSites]
  );

  const onUploadMeasurementFile = (measuringSiteId?: number) => {
    dispatch(
      push(`/measurements/new/?initialMeasuringSiteId=${measuringSiteId ? measuringSiteId : ''}`)
    );
  };

  const measuringSite =
    filters.measuringSite && measuringSitesEntity.data
      ? measuringSitesEntity.data.find((site) => site.id === parseInt(filters.measuringSite, 10))
      : undefined;

  const mapProps = getMapProps(measuringSitesEntity.data, filters, browserLocation);

  const onMapZoomAnim: ZoomAnimEventHandlerFn = (e: ZoomAnimEvent) => {
    filterService.setValues({
      latLng: convertToCoordinates(e.target.getCenter()),
      zoom: e.target.getZoom(),
    });
  };
  const onMapDragEnd: DragEndEventHandlerFn = (e: DragEndEvent) =>
    filterService.setValues({ latLng: convertToCoordinates(e.target.getCenter()) }, ['address']);

  return (
    <Fragment>
      <LoadingOrErrorWrapper swrEntity={measurementsEntity} showLoading={false}>
        <LoadingOrErrorWrapper swrEntity={measuringSitesEntity}>
          <MainContainer>
            <LeftContainer>
              <LeftContent id="scrollableDiv">
                <Segment secondary basic>
                  <FilterBox
                    from={dateRangeFilter.dateAfter}
                    to={dateRangeFilter.dateBefore}
                    addressResults={addressResults}
                    geocoderQueryTemplate={config.map.geocoderQueryTemplate}
                    measurements={paginationState.measurements}
                    measuringSite={measuringSite}
                    measuringSites={measuringSitesEntity.data}
                    isSuperuser={isSuperuser}
                    selectedOrganization={selectedOrganization}
                    organizationCollectionEntity={organizationCollectionEntity}
                    markedMeasurements={filterService.getFilters().markedMeasurements}
                    onSetAddress={filterService.setAddress}
                    onSetAddressResults={setAddressResults}
                    onCloseGeocoderDropdown={clearAddressResults}
                    onSetDateRange={setDateRange}
                    onAddMarkedMeasurement={addMarkedMeasurement}
                    onRemoveMarkedMeasurement={removeMarkedMeasurement}
                    onGotoComparison={onCompareMeasuringSites}
                    onCreateMeasuringSite={onCreateMeasuringSite}
                    onSelectMeasuringSite={filterService.selectMeasuringSite}
                    onGotoMeasurement={onGotoMeasurement}
                    onUploadMeasurementFile={onUploadMeasurementFile}
                    onEditMeasuringSite={onEditMeasuringSite}
                    onDuplicateMeasuringSite={onDuplicateMeasuringSite}
                    setSelectedOrganization={setSelectedOrganization}
                    resetPaginator={resetPaginator}
                  />
                  <Divider />
                  {(filters.markedMeasurements || []).length === 2 && (
                    <Button
                      basic
                      primary
                      icon="exchange"
                      content={<T>Compare</T>}
                      onClick={() =>
                        history.push(
                          `/compare-measurements/argos/${(filters.markedMeasurements || []).join(
                            '/'
                          )}`
                        )
                      }
                    />
                  )}
                </Segment>
                <Segment basic>
                  {filteredMeasurements.current === null ? (
                    <LoadingSpinner />
                  ) : (
                    <Fragment>
                      {measurements && !filteredMeasurements.current.length && (
                        <Message icon color="blue">
                          <Icon name="info circle" />
                          <Message.Content>
                            <Message.Header>
                              <T>No measurements</T>
                            </Message.Header>
                            <T>No measurements found</T>
                          </Message.Content>
                        </Message>
                      )}
                      {!!filteredMeasurements.current.length && (
                        <MeasurementLazyLoader
                          limit={limit}
                          setOffset={setOffset}
                          hasMore={checkMorePages}
                          isLoading={measurementsEntity.isLoading}
                          paginationState={paginationState}
                          setPaginationState={setPaginationState}
                        >
                          <MeasurementsTable
                            measurements={paginationState.measurements}
                            measuringSites={measuringSitesEntity.data}
                            markedMeasurements={filters.markedMeasurements}
                            onHoverRow={hoverMeasurementRow}
                            onExitRow={exitMeasurementRow}
                            onMarkMeasurement={addMarkedMeasurement}
                            onUnmarkMeasurement={removeMarkedMeasurement}
                            onResetAllMeasurementMarkers={filterService.resetAllMeasurementMarkers}
                            onSelectMeasuringSite={filterService.selectMeasuringSite}
                            onGotoMeasurement={onGotoMeasurement}
                            onEditMeasurement={onEditMeasurement}
                            onDeleteMeasurement={onDeleteMeasurement}
                            onEditMeasuringSite={onEditMeasuringSite}
                            onDuplicateMeasuringSite={onDuplicateMeasuringSite}
                            orderingExpression={orderingExpression}
                            setOrderingExpression={setOrderingExpression}
                          />
                        </MeasurementLazyLoader>
                      )}
                      {checkMorePages() && <LoadingSpinner />}
                    </Fragment>
                  )}
                </Segment>
              </LeftContent>
            </LeftContainer>
            <BiggerThanMobile>
              <RightContainer>
                <MeasuringSiteMap
                  mapProps={mapProps}
                  mapConfig={config.map}
                  currentPosition={browserLocation}
                  tileLayerUrl={config.map.tileLayerUrl}
                  measuringSites={measuringSitesEntity.data}
                  highlightedMarkers={highlightedMeasuringSites}
                  selectedMeasuringSite={measuringSite ? measuringSite.id : undefined}
                  onSelectMeasuringSite={(id) => filterService.selectMeasuringSite(id)}
                  onMapZoomAnim={onMapZoomAnim}
                  onMapDragEnd={onMapDragEnd}
                />
              </RightContainer>
            </BiggerThanMobile>
          </MainContainer>
        </LoadingOrErrorWrapper>
      </LoadingOrErrorWrapper>
    </Fragment>
  );
};

export default MapScreen;
