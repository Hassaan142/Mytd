//@flow
import React, { useRef, useCallback, useState, useEffect, useMemo } from 'react';
import { MapContainer as LeafletMap, TileLayer, Marker, useMapEvent } from 'react-leaflet';
import get from 'lodash/get';
import { coordinatesToArrayCoordinates, getIconTypeForMeasuringSite } from 'modules/map/util';
import markerIcons from 'modules/map/markers';
import GeocodingSearchProvider from 'modules/map/components/Geocoder/SearchProviders/Geocoding';
import { MapContainer } from 'modules/measurements/components/EditMeasuringSiteScreen/Styled';
import type { MeasuringSite } from 'modules/measurements/typedefs';
import type { MapConfig, MapProps } from 'modules/map/typedefs';
import type { ISearchProvider } from 'modules/map/components/Geocoder/typedefs';

type Props = {
  mapProps: MapProps,
  mapConfig: MapConfig,
  measuringSites: MeasuringSite[],
  isCreatingOrUpdating: boolean,
  coordinates: Coordinates,
  highlightedMarkerSiteId: ?string,
  selectedMeasuringSiteId?: string,
  onSelectMeasuringSite: (string) => void,
  onUpdateLocation: ({}) => void,
  locationInitialUpdate: boolean,
};

const useSearchProvider = (geocoderQueryTemplate: string): ISearchProvider => {
  const searchProviderRef = useRef(null);
  if (searchProviderRef.current === null) {
    searchProviderRef.current = new GeocodingSearchProvider(geocoderQueryTemplate, false);
  }
  return searchProviderRef.current;
};

const Map = (props: Props, ref: *) => {
  const {
    mapProps,
    mapConfig,
    measuringSites,
    coordinates,
    highlightedMarkerSiteId,
    selectedMeasuringSiteId,
    isCreatingOrUpdating,
    onSelectMeasuringSite,
    onUpdateLocation,
  } = props;

  const prevMapProps = useRef(mapProps);
  const searchProvider = useSearchProvider(mapConfig.geocoderQueryTemplate);
  const [isPerformingSearch, setIsPerformingSearch] = useState(false);

  const updateLocation = useCallback(
    (lat, lng) => {
      if (isPerformingSearch) return;
      setIsPerformingSearch(true);
      searchProvider
        .performSearch(`${lat},${lng}`)
        .then((address) => {
          onUpdateLocation({ latitude: lat, longitude: lng, address });
        })
        .finally(() => {
          setIsPerformingSearch(false);
        });
    },
    [isPerformingSearch, searchProvider, onUpdateLocation]
  );

  const updateNewMeasuringSiteLocation = useMemo(
    () => ({
      dragend(event) {
        if (isPerformingSearch) return;
        const branch = event.target.getLatLng();
        if (branch) {
          const { lat, lng } = branch;
          updateLocation(lat, lng);
        }
      },
    }),
    []
  );

  const MapClickHandler = () => {
    useMapEvent('click', (event) => {
      const { lat, lng } = event.latlng;
      updateLocation(lat, lng);
    });
    return null;
  };

  const MapEffect = () => {
    useEffect(() => {
      const shouldUpdate =
        prevMapProps.current.zoom === mapProps.zoom &&
        prevMapProps.current?.bounds === mapProps?.bounds;

      if (!shouldUpdate) {
        if (mapProps.bounds) {
          ref.current.fitBounds(mapProps.bounds, mapProps.boundsOptions);
        } else {
          ref.current.setView(mapProps.center, mapProps.zoom);
        }

        prevMapProps.current = mapProps;
      }
    }, [mapProps, mapProps.bounds]);

    return null;
  };

  return (
    <div>
      <MapContainer>
        <LeafletMap
          key={mapProps.center}
          {...mapProps}
          ref={ref}
        >
          <MapEffect />
          <MapClickHandler />
          <TileLayer url={mapConfig.tileLayerUrl} attribution={mapConfig.attribution} maxZoom={25}/>
          {isCreatingOrUpdating && (
            <Marker
              key="newMeasuringSite"
              draggable
              position={coordinatesToArrayCoordinates(coordinates)}
              icon={markerIcons.argosNew.default}
              eventHandlers={updateNewMeasuringSiteLocation}
            />
          )}
          {measuringSites.map((site) => {
            const iconType = getIconTypeForMeasuringSite(site);
            const markerIcon =
              highlightedMarkerSiteId === site.id
                ? markerIcons[iconType].active
                : selectedMeasuringSiteId === site.id
                  ? markerIcons[iconType].active
                  : markerIcons[iconType].default;
            return (
              <Marker
                key={site.id}
                position={coordinatesToArrayCoordinates(site.coordinates)}
                icon={markerIcon}
                eventHandlers={{
                  click: () => {
                    onSelectMeasuringSite(site.id);
                  },
                }}
              />
            );
          })}
        </LeafletMap>
      </MapContainer>
    </div>
  );
};

export default React.forwardRef(Map);
