//@flow
import React, { useRef, memo } from 'react';

import { MapContainer as LeafletMap, TileLayer, Marker } from 'react-leaflet';
import { coordinatesToArrayCoordinates, getIconTypeForMeasuringSite } from 'modules/map/util';
import markerIcons from 'modules/map/markers';
import type { MeasuringSite } from 'modules/measurements/typedefs';
import type { MapConfig } from 'modules/map/typedefs';
import { getMaxBounds } from 'modules/map/util';

type Props = {
  mapConfig: MapConfig,
  measuringSite: MeasuringSite,
};

const Map = (props: Props) => {
  const { mapConfig, measuringSite } = props;
  const map = useRef();

  const updateSize = () => {
    !!map.current && map.current.invalidateSize();
  };

  const coordinates =
    measuringSite.coordinates && coordinatesToArrayCoordinates(measuringSite.coordinates);
  const iconType = getIconTypeForMeasuringSite(measuringSite);

  return (
    <LeafletMap
      ref={elem => (map.current = elem)}
      center={coordinates}
      zoom={16}
      maxZoom={19}
      minZoom={2}
      maxBounds={getMaxBounds()}
      maxBoundsViscosity={1.0}
      scrollWheelZoom={false}
    >
      <TileLayer
        url={mapConfig.tileLayerUrl}
        attribution={mapConfig.attribution}
        onLoad={updateSize}
      />
      <Marker key="measuringSite" position={coordinates} icon={markerIcons[iconType].default} />
    </LeafletMap>
  );
};

export default memo(Map, () => true);
