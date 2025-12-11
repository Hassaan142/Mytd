//@flow
import React, { useRef, useState, useCallback, useEffect, useMemo } from 'react';
import { T, useTranslators } from 'lib/lioness';
import { Divider, Message, Segment } from 'semantic-ui-react';
import omit from 'lodash/omit';

import { getCrudNonFieldErrorCodes } from 'modules/app/util';
import * as actionCreators from 'modules/measurements/actionCreators';
import * as mapPropDetectors from 'modules/map/components/MapScreen/util';
import Map from 'modules/measurements/components/SelectMeasuringSiteScreen/Map';
import Geocoder from 'modules/map/components/Geocoder';
import CreateOrUpdateMeasuringSite from './CreateOrUpdateMeasuringSite';
import ChooseMeasurementSite from './ChooseMeasurementSite';
import { Container } from './Styled';
import type { MapProps } from 'modules/map/typedefs';
import type { Config } from 'typedefs';
import type { AddressLatLng } from 'modules/map/components/Geocoder';
import type { MeasuringSite } from 'modules/measurements/typedefs';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';
import { useGlobalAction } from 'lib/comms_v2/nonGetActions';
import { getMaxBounds } from 'modules/map/util';
import isEmpty from 'lodash/isEmpty';

type Props = {
  config: Config,
  initialMeasuringSiteId?: string,
  createOrUpdateEnabled?: boolean,
  deleteInitialMeasuringSiteEnabled?: boolean,
  onSelectMeasuringSite?: (?number) => void,
};

const initialMapProps: MapProps = {
  zoom: 7,
  maxZoom: 19,
  minZoom: 2,
  center: [51.163375, 10.447683],
  maxBounds: getMaxBounds(),
  maxBoundsViscosity: 1.0,
};

const findMeasuringSite = (measuringSites: MeasuringSite[], id: number) => ({
  ...measuringSites.find((site) => site.id === id),
});

const getCenterCoordinates = (mapRef: *) => {
  const leafletElement = mapRef || {};
  const { lat, lng } = leafletElement.getCenter();
  return {
    latitude: lat,
    longitude: lng,
  };
};

const SelectMeasuringSiteScreen = (props: Props) => {
  const {
    config,
    initialMeasuringSiteId,
    createOrUpdateEnabled = true,
    onSelectMeasuringSite,
    deleteInitialMeasuringSiteEnabled = false,
  } = props;

  // Update and delete state
  const stateTemplate = useMemo(
    () => ({
      pending: false,
      createResponse: {},
      createError: undefined,
      updateResponse: {},
      updateError: undefined,
      deleteResponse: undefined,
      deleteError: undefined,
    }),
    []
  );
  const [createUpdateState, setCreateUpdateState] = useState(stateTemplate);

  const { t } = useTranslators();

  const createSite = useGlobalAction(actionCreators.createMeasuringSite);
  const updateSite = useGlobalAction(actionCreators.updateMeasuringSite);
  const deleteSite = useGlobalAction(actionCreators.deleteMeasuringSite);

  const leafletMapRef = useRef(null);
  const [addressResults, setAddressResults] = useState([]);
  const [mapProps, setMapProps] = useState(initialMapProps);
  const [isCreatingOrUpdating, setIsCreatingOrUpdating] = useState(false);
  const [measuringSiteId, setMeasuringSiteId] = useState(initialMeasuringSiteId);
  const [coordinates, setCoordinates] = useState({});
  const [address, setAddress] = useState(undefined);
  const measuringSitesEntity = useGlobalSWR(actionCreators.getMeasuringSites(), []);
  const measuringSite = findMeasuringSite(measuringSitesEntity.data, measuringSiteId);

  const clearStateStatus = useCallback(
    (toInitial = true) => {
      toInitial && setCreateUpdateState(stateTemplate);

      !toInitial &&
        setCreateUpdateState({
          ...createUpdateState,
          createResponse: undefined,
          updateResponse: undefined,
          deleteResponse: undefined,
        });
    },
    [createUpdateState, stateTemplate]
  );

  const onMeasuringSiteSelected = useCallback(
    (id: number) => {
      clearStateStatus();
      onSelectMeasuringSite(id);
      setMeasuringSiteId(id);
    },
    [clearStateStatus, onSelectMeasuringSite]
  );

  const selectAddress = useCallback(
    (value: AddressLatLng) => {
      setMapProps({
        ...omit(mapProps, 'bounds'),
        center: [value.latLng.latitude, value.latLng.longitude],
        zoom: 14,
      });
    },
    [mapProps]
  );

  const updateLocation = useCallback((location: any) => {
    const { address, ...latlng } = location;
    setCoordinates(latlng);
    setAddress(isEmpty(address) || address == null ? {} : address);
  }, []);

  useEffect(() => {
    if (measuringSitesEntity.data && measuringSitesEntity.data.length) {
      const mapPropsDetected = mapPropDetectors.getMapPropsFromMeasurementSites(
        initialMapProps,
        measuringSiteId
          ? [findMeasuringSite(measuringSitesEntity.data, measuringSiteId)]
          : measuringSitesEntity.data,
        10
      );
      setMapProps(mapPropsDetected);
    }
  }, [measuringSiteId, measuringSitesEntity.data]);

  const resetMeasuringSiteAndID = () => {
    setMeasuringSiteId(undefined);
    onSelectMeasuringSite(undefined);
  };

  const toggleIsCreatingOrUpdatingOn = (create: boolean = false) => {
    setCoordinates(
      create ? getCenterCoordinates(leafletMapRef.current) : measuringSite.coordinates
    );
    clearStateStatus();
    onSelectMeasuringSite(undefined);
    setIsCreatingOrUpdating(true);
  };

  const toggleIsCreatingOrUpdatingOff = () => {
    clearStateStatus();
    onSelectMeasuringSite(measuringSiteId);
    setIsCreatingOrUpdating(false);
  };

  const clearAddressResults = () => setAddressResults([]);

  const onCreateOrUpdateMeasuringSite = (name: string) => {
    const values = { name, coordinates, address };
    clearStateStatus();
    setCreateUpdateState({
      ...createUpdateState,
      pending: true,
    });

    const createOrUpdateSitePromise = measuringSiteId
      ? updateSite(measuringSiteId, values)
      : createSite(values);

    const whichAction = measuringSiteId ? 'update' : 'create';

    createOrUpdateSitePromise
      .then((response) => {
        setCreateUpdateState({
          ...createUpdateState,
          pending: false,
          [`${whichAction}Response`]: response,
        });

        if (whichAction === 'create') {
          const mutateState = measuringSitesEntity.data;
          mutateState.push(response);
          measuringSitesEntity.mutate(mutateState);
        } else measuringSitesEntity.mutate();

        setMeasuringSiteId(response.id);
        onSelectMeasuringSite(response.id);
        setIsCreatingOrUpdating(false);
      })
      .catch((response) => {
        setCreateUpdateState({
          ...createUpdateState,
          pending: false,
          [`${whichAction}Error`]: response,
        });
        measuringSitesEntity.mutate();
      });
  };

  const onDeleteMeasuringSite = (id: number) => {
    clearStateStatus();
    setCreateUpdateState({
      ...createUpdateState,
      pending: true,
    });
    deleteSite(id)
      .then((response) => {
        setCreateUpdateState({
          ...createUpdateState,
          pending: false,
          deleteResponse: response,
        });
        resetMeasuringSiteAndID();
        measuringSitesEntity.mutate();
      })
      .catch((response) => {
        setCreateUpdateState({
          ...createUpdateState,
          pending: false,
          deleteError: response,
        });
      });
  };

  const isLoading = measuringSitesEntity.isLoading || createUpdateState.pending;
  const measurementDefaultName = address
    ? `${address.street ? `${address.street}, ` : ''}${
        address.postalCode ? `${address.postalCode} ` : ''
      }${address.city ? address.city : ''}`
    : undefined;

  return (
    <LoadingOrErrorWrapper swrEntity={measuringSitesEntity} showLoading={false}>
      {createUpdateState.deleteResponse && (
        <Message attached color="green" content={<T>Measuring site has been deleted.</T>} />
      )}
      {createUpdateState.createResponse && createUpdateState.createResponse.id && (
        <Message attached color="green" content={<T>Measuring site has been created.</T>} />
      )}
      {createUpdateState.updateResponse && createUpdateState.updateResponse.id && (
        <Message attached color="green" content={<T>Measuring site has been updated.</T>} />
      )}
      {(createUpdateState.updateError || createUpdateState.createError) &&
        getCrudNonFieldErrorCodes(
          createUpdateState.updateError || createUpdateState.createError
        ).map(
          (code: string | null) =>
            code && (
              <Message
                attached
                key={code}
                color="red"
                content={
                  code === 'unique' ? (
                    <T>Measuring site with this coordinates already exists.</T>
                  ) : (
                    <T>Unknown error.</T>
                  )
                }
              />
            )
        )}
      <Segment as={Container} basic>
        {isCreatingOrUpdating ? (
          <CreateOrUpdateMeasuringSite
            isLoading={isLoading}
            measuringSite={measuringSite}
            defaultName={measurementDefaultName}
            onConfirm={onCreateOrUpdateMeasuringSite}
            onCancel={toggleIsCreatingOrUpdatingOff}
          />
        ) : (
          <ChooseMeasurementSite
            isLoading={isLoading}
            createOrUpdateEnabled={createOrUpdateEnabled}
            deleteEnabled={
              measuringSiteId !== initialMeasuringSiteId || deleteInitialMeasuringSiteEnabled
            }
            measuringSiteId={measuringSiteId}
            onToggleCreateOrUpdateOn={toggleIsCreatingOrUpdatingOn}
            onSelectMeasuringSite={onMeasuringSiteSelected}
            onDeleteMeasuringSite={onDeleteMeasuringSite}
          />
        )}
      </Segment>
      <Geocoder
        placeholder={t('Search address')}
        results={addressResults}
        queryTemplate={config.map.geocoderQueryTemplate}
        onSelectAddress={selectAddress}
        onSetResults={setAddressResults}
        onCloseDropdown={clearAddressResults}
      />
      <Divider hidden style={{ margin: '3px' }} />
      <Map
        ref={leafletMapRef}
        mapProps={mapProps}
        mapConfig={config.map}
        measuringSites={
          isCreatingOrUpdating || measuringSitesEntity.isLoading ? [] : measuringSitesEntity.data
        }
        coordinates={coordinates}
        highlightedMarkerSiteId={measuringSiteId}
        isCreatingOrUpdating={isCreatingOrUpdating}
        onSelectMeasuringSite={onMeasuringSiteSelected}
        onUpdateLocation={updateLocation}
      />
    </LoadingOrErrorWrapper>
  );
};

export default SelectMeasuringSiteScreen;
