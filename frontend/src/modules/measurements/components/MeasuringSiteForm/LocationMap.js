//@flow
import React, { PureComponent } from 'react';
import get from 'lodash/get';
import { MapContainer as LeafletMap, TileLayer, Marker } from 'react-leaflet';

import { coordinatesToArrayCoordinates } from 'modules/map/util';
import markerIcons from 'modules/map/markers';
import type { MapConfig, MapProps } from 'modules/map/typedefs';
import { MapContainer } from 'modules/measurements/components/EditMeasuringSiteScreen/Styled';

import GeocodingSearchProvider from 'modules/map/components/Geocoder/SearchProviders/Geocoding';
import type { ISearchProvider } from 'modules/map/components/Geocoder/SearchProviders';

type Props = {
  config: MapConfig,
  onUpdateLocation: Function,
  location: Coordinates,
  geocodeAddress: boolean,
  mapProps: MapProps,
  locationInitialUpdate: boolean,
};

class LocationMap extends PureComponent<Props> {
  // $FlowFixMe values are set in constructor
  map = null;
  searchProvider: ISearchProvider;

  constructor(props) {
    super(props);
    if (this.props.geocodeAddress) {
      this.searchProvider = new GeocodingSearchProvider(
        this.props.config.geocoderQueryTemplate,
        false /*process.env.NODE_ENV === 'development'*/
      );
    }

    if (this.props.locationInitialUpdate) {
      this.updateLocation(this.props.location.latitude, this.props.location.longitude);
    }
  }

  updateLocation = (lat, lng) => {
    if (this.props.geocodeAddress) {
      this.searchProvider.performSearch(`${lat},${lng}`).then((address) => {
        this.props.onUpdateLocation({ latitude: lat, longitude: lng, address });
      });
    } else {
      this.props.onUpdateLocation({ latitude: lat, longitude: lng });
    }
  };

  onChangeMarker = (event) => {
    const branch = event.target.getLatLng();
    if (branch) {
      const { lat, lng } = branch;
      this.updateLocation(lat, lng);
    }
  };

  componentDidUpdate(prevProps) {
    if (this.map && this.props.location !== prevProps.location) {
      this.fitMapToBounds();
    }
  }

  fitMapToBounds() {
    const { location } = this.props;
    const center = coordinatesToArrayCoordinates(location);
    if (this.map) {
      this.map.setView(center);
    }
  }

  render() {
    const { config, mapProps, location } = this.props;

    return (
      <div>
        <MapContainer>
          <LeafletMap
            key={mapProps.center}
            {...mapProps}
            ref={(elem) => (this.map = elem)}
            eventHandlers={{ click: this.onChangeMarker }}
          >
            <TileLayer url={config.tileLayerUrl} attribution={config.attribution} />
            <Marker
              key="currentPosition"
              draggable
              position={coordinatesToArrayCoordinates(location)}
              icon={markerIcons.argos.active}
              eventHandlers={{ dragend: this.onChangeMarker }}
            />
          </LeafletMap>
        </MapContainer>
      </div>
    );
  }
}

export default LocationMap;
