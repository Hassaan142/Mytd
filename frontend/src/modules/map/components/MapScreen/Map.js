//@flow
import React, { memo, useEffect, useRef } from 'react';
import ReactDOMServer from 'react-dom/server';
import isEqual from 'lodash/isEqual';
import type { DragEndEventHandlerFn, Map as LeafletMapType, ZoomAnimEventHandlerFn } from 'leaflet';
import { MapContainer as LeafletMap, Marker, Popup, TileLayer, useMapEvents } from 'react-leaflet';
import { useTranslators } from 'lib/lioness';
import { coordinatesToArrayCoordinates, getIconTypeForMeasuringSite } from 'modules/map/util';
import markerIcons from 'modules/map/markers';
import type { MeasuringSite } from 'modules/measurements/typedefs';
import type { Coordinates, MapConfig, MapProps } from 'modules/map/typedefs';

const MapEffect = (props: {
  mapProps: MapProps,
  prevMapProps: MapProps,
  map: Ref,
  onMapZoomAnim: ZoomAnimEventHandlerFn,
  onMapDragEnd: DragEndEventHandlerFn,
}) => {
  const { mapProps, prevMapProps, map, onMapZoomAnim, onMapDragEnd } = props;
  useEffect(() => {
    if (prevMapProps.current.zoom !== mapProps.zoom) {
      if (mapProps.bounds) {
        map.current.fitBounds(mapProps.bounds, mapProps.boundsOptions);
      } else {
        map.current.setView(mapProps.center, mapProps.zoom);
      }

      prevMapProps.current = mapProps;
    }
  }, [map, mapProps, prevMapProps]);

  useMapEvents({
    zoomanim: onMapZoomAnim,
    dragend: onMapDragEnd,
  });
  return null;
};

type Props = {
  currentPosition?: Coordinates,
  mapProps: MapProps,
  mapConfig: MapConfig,
  measuringSites: MeasuringSite[],
  newMeasuringSite?: MeasuringSite,
  highlightedMarkers: number[],
  selectedMeasuringSite?: number,
  onSelectMeasuringSite: (number) => void,
  onCenterChanged: Function,
  onMapZoomAnim?: ZoomAnimEventHandlerFn,
  onMapDragEnd?: DragEndEventHandlerFn,
};

const Map = (props: Props) => {
  const {
    mapProps,
    mapConfig,
    currentPosition,
    measuringSites,
    newMeasuringSite,
    selectedMeasuringSite,
    highlightedMarkers,
    onSelectMeasuringSite,
    onMapZoomAnim,
    onMapDragEnd,
  } = props;
  const { t } = useTranslators();
  const map: { current: LeafletMapType } = useRef(null);
  const prevMapProps = useRef(mapProps);

  const currentPositionPopup = ReactDOMServer.renderToStaticMarkup(t('Your current position'));
  if (!!mapProps.bounds && isEqual(mapProps.bounds._northEast, mapProps.bounds._southWest)) {
    delete mapProps.bounds;
  }

  useEffect(() => {
    !!map.current && map.current.invalidateSize();
  }, [map]);
  useEffect(() => {
    if (map.current && !selectedMeasuringSite && mapProps.bounds) {
      map.current.fitBounds(mapProps.bounds, mapProps.boundsOptions);
    }
  }, [selectedMeasuringSite, mapProps.bounds, mapProps.boundsOptions]);

  return (
    <LeafletMap key={mapProps.center} {...mapProps} ref={map}>
      <MapEffect
        mapProps={mapProps}
        prevMapProps={prevMapProps}
        map={map}
        onMapZoomAnim={onMapZoomAnim}
        onMapDragEnd={onMapDragEnd}
      />
      <TileLayer url={mapConfig.tileLayerUrl} attribution={mapConfig.attribution} maxZoom={25} />
      {newMeasuringSite && (
        <Marker
          key="newMeasuringSite"
          draggable
          position={coordinatesToArrayCoordinates(newMeasuringSite.coordinates)}
          icon={markerIcons.workcase.default}
        />
      )}
      {currentPosition && (
        <Marker
          key="current"
          position={coordinatesToArrayCoordinates(currentPosition)}
          icon={markerIcons.workcase.default}
        >
          <Popup>
            <div>{currentPositionPopup}</div>
          </Popup>
        </Marker>
      )}

      {measuringSites.map((site: MeasuringSite) => {
        const iconType = getIconTypeForMeasuringSite(site);
        const markerIcon = highlightedMarkers.includes(site.id)
          ? markerIcons[iconType].active
          : selectedMeasuringSite === site.id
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
  );
};

export default memo(Map);
