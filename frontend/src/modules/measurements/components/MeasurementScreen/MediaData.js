//@flow
import React from 'react';
import { T } from 'lib/lioness';
import { Menu, Tab } from 'semantic-ui-react';
import ReactImageFallback from 'react-image-fallback';
import ImagePlaceholder from 'modules/app/components/ImagePlaceholder';
import { MapContainer } from './Styled';
import CurrentSelectionData from './CurrentSelectionData/CurrentSelectionData';
import Map from './Map';
import type {
  MeasurementDataGetFilters,
  Measurement,
  MeasurementData,
  MeasuringSite,
} from 'modules/measurements/typedefs';
import type { MapConfig } from 'modules/map/typedefs';
import type { Configuration } from 'modules/auth/typedefs';

type Props = {
  filters?: MeasurementDataGetFilters,
  measurement: Measurement,
  configuration?: Configuration,
  measurementData?: MeasurementData,
  measuringSite: MeasuringSite,
  mapConfig: MapConfig,
  isLoadingMeasurement: boolean,
  isLoadingMeasurementData?: boolean,
  isLoadingMeasuringSite: boolean,
  speedMetric?: string,
  vehicleClasses: string[],
};

const MediaData = (props: Props) => {
  const {
    filters,
    measurement,
    configuration,
    measurementData,
    measuringSite,
    mapConfig,
    isLoadingMeasurement,
    isLoadingMeasurementData,
    isLoadingMeasuringSite,
    speedMetric,
    vehicleClasses,
  } = props;

  const TabPaneCurrentSelection = () => (
    <Tab.Pane>
      <h3 style={{ marginLeft: 8 }}>
        <T>Selected timeframe</T>
      </h3>
      <CurrentSelectionData
        measurementData={measurementData}
        configuration={configuration}
        filters={filters}
        measurement={measurement}
        measuringSite={measuringSite}
        isLoadingMeasurementData={isLoadingMeasurementData}
        speedMetric={speedMetric}
        vehicleClasses={vehicleClasses}
      />
    </Tab.Pane>
  );

  const TabPaneMap = () => (
    <Tab.Pane>
      <MapContainer>
        {!isLoadingMeasuringSite && <Map measuringSite={measuringSite} mapConfig={mapConfig} />}
      </MapContainer>
    </Tab.Pane>
  );

  const TabPaneImageFallback = () => <ImagePlaceholder width="100%" title={<T>no image</T>} />;
  const TabPaneImage = () => (
    <Tab.Pane>
      {measurement.snapshot.url ? (
        <ReactImageFallback
          alt="Snapshot"
          src={measurement.snapshot.url}
          fallbackImage={<TabPaneImageFallback />}
          width="100%"
        />
      ) : (
        <TabPaneImageFallback />
      )}
    </Tab.Pane>
  );

  return (
    <div style={{ marginTop: 16 }}>
      <Tab
        panes={[
          ...(measurementData
            ? [
                {
                  menuItem: (
                    <Menu.Item key="selection">
                      <T>Selection</T>
                    </Menu.Item>
                  ),
                  render: TabPaneCurrentSelection,
                },
              ]
            : []),
          {
            menuItem: (
              <Menu.Item disabled={isLoadingMeasuringSite} key="map">
                <T>Map</T>
              </Menu.Item>
            ),
            render: TabPaneMap,
          },
          {
            menuItem: (
              <Menu.Item disabled={isLoadingMeasurement} key="image">
                <T>Image</T>
              </Menu.Item>
            ),
            render: TabPaneImage,
          },
        ]}
      />
    </div>
  );
};

export default MediaData;
