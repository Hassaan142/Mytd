//@flow
import React, { useCallback } from 'react';
import { Icon, Menu, Tab } from 'semantic-ui-react';
import get from 'lodash/get';
import type {
  ArgosMeasurement,
  Direction,
  Distance,
  MeasurementDataSet,
  Polygon,
  PortLine,
} from 'modules/measurements/typedefs';
import type { SWREntity } from 'lib/comms_v2/typeDefs';
import { AnalysisProvider } from '../../context/Analysis';

type Props = {
  measurementEntity: SWREntity<ArgosMeasurement>,
  onSave: (number, *, boolean) => void,
  FormComponent: *,
  getIsDataSetValid?: (MeasurementDataSet) => boolean,
  crudState: any,
  clearStateStatus: Function,
  inferPortLinesFromDistanceLine: Function,
  forceLegacyLinesEditor?: boolean,
};

const PaneEditMeasurementDataSetsFormWrapper = (props: Props) => {
  const {
    measurementEntity,
    onSave,
    FormComponent,
    crudState,
    clearStateStatus,
    getIsDataSetValid = () => true,
    inferPortLinesFromDistanceLine,
    forceLegacyLinesEditor = false,
  } = props;
  const measurement: ArgosMeasurement = (measurementEntity.data && measurementEntity.data) || {};
  const dataSets = measurement.dataSets || [];
  const updateError = get(crudState.updateError, 'dataSets.0', crudState.updateError || {});
  const onUpdateDataSet = useCallback(
    (
      dataSetId: number,
      directions: Direction[],
      portLines: PortLine[],
      distances?: Distance[],
      polygons?: Polygon[],
      directionsPedestriansCls?: Directions[],
      directionOptions,
      pedestrianDirectionOptions
    ) => {
      const dataSet = {
        id: dataSetId,
        ...(portLines ? { portLines } : {}),
        ...(directions ? { directions } : {}),
        ...(distances
          ? {
              distances: distances.map((distance) => ({
                ...distance,
                fromPortLine: portLines[0].name,
                toPortLine: portLines[1].name,
              })),
            }
          : {}),
        ...(polygons ? { polygons } : {}),
        ...(directionsPedestriansCls ? { directionsPedestriansCls } : {}),
      };

      const isPrimaryDataSet: boolean = dataSetId === dataSets[0]?.id;
      onSave({
        data_sets: [dataSet],
        directionNames: isPrimaryDataSet
          ? portLines
              .filter((pl) => !pl.disabled)
              .reduce(
                (acc, portLine, idx) => ({
                  ...acc,
                  [directions[idx]]: portLine.name,
                }),
                {}
              )
          : directionOptions,
        ...(polygons && directionsPedestriansCls.length === polygons.length
          ? {
              directionNamesPedestriansCls: isPrimaryDataSet
                ? polygons.reduce(
                    (acc, polygons, idx) => ({
                      ...acc,
                      [directionsPedestriansCls[idx]]: polygons.name,
                    }),
                    {}
                  )
                : pedestrianDirectionOptions,
            }
          : {}),
      });
    },
    [onSave]
  );

  // TODO: -Hassan: Critical! direction options for pedestrian polygons in merged measurements
  return (
    <Tab.Pane>
      <Tab
        menu={{ secondary: true, pointing: true }}
        onTabChange={clearStateStatus}
        panes={dataSets.map((dataSet: MeasurementDataSet, index) => {
          return {
            menuItem: (
              <Menu.Item key={`instrument-${dataSet.measuringInstrumentSerial}`}>
                {dataSet.measuringInstrumentSerial}
                {!getIsDataSetValid(dataSet) && <Icon name="exclamation" color="red" />}
              </Menu.Item>
            ),
            // eslint-disable-next-line react/display-name
            render: () => (
              <Tab.Pane attached={false} key={`instrument-${dataSet.measuringInstrumentSerial}`}>
                <AnalysisProvider>
                  <FormComponent
                    measurementId={measurement.id}
                    instrumentType={measurement.instrumentType}
                    dataSet={dataSet}
                    forceLegacyEditor={forceLegacyLinesEditor}
                    onSave={(
                      directions: Direction[],
                      portLines: PortLine[],
                      distances?: Distance[],
                      polygons?: Polygon[],
                      polygonDirections?: Direction[],
                      directionOptions,
                      pedestrianDirectionOptions
                    ) =>
                      onUpdateDataSet(
                        dataSet.id,
                        directions,
                        portLines,
                        distances && distances,
                        polygons && polygons,
                        polygonDirections && polygonDirections,
                        directionOptions,
                        pedestrianDirectionOptions
                      )
                    }
                    isSaving={crudState.pending}
                    isLoading={crudState.pending || measurementEntity.isLoading}
                    isSuccess={!!crudState.isSuccess}
                    hasErrors={Object.keys(updateError).length > 0}
                    saveErrors={updateError}
                    directionOptions={index === 0 ? undefined : measurement.directionNames || {}}
                    pedestrianDirectionOptions={
                      index === 0 ? undefined : measurement.directionNamesPedestriansCls || {}
                    }
                    inferPortLinesFromDistanceLine={inferPortLinesFromDistanceLine}
                    polygonMode={measurement.dataSets[0].polygonMode}
                  />
                </AnalysisProvider>
              </Tab.Pane>
            ),
          };
        })}
      />
    </Tab.Pane>
  );
};

export default PaneEditMeasurementDataSetsFormWrapper;
