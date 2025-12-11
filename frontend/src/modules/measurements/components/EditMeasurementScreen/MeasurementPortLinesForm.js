//@flow
import { T } from 'lib/lioness';
import cloneDeep from 'lodash/cloneDeep';
import isEmpty from 'lodash/isEmpty';
import isEqual from 'lodash/isEqual';
import omit from 'lodash/omit';
import { FormSaveButton, FormSuccessMessage } from 'modules/app/components/BaseForm';
import CrudBaseErrorMessage from 'modules/app/components/CrudStatusMessages/CrudBaseErrorMessage';
import { ErrorMessage } from 'modules/app/components/StatusMessages';
import EditPortLinesScreen from 'modules/measurements/components/EditPortLinesScreen';
import type {
  Direction,
  Distance,
  MeasurementDataSet,
  Polygon,
  PortLine,
} from 'modules/measurements/typedefs';
import { ArgosMeasurementDataSet } from 'modules/measurements/typedefs';
import { Fragment, useCallback, useState } from 'react';
import { Dimmer, Form, Loader, Message } from 'semantic-ui-react';

type Props = {
  instrumentType: string,
  measurementId: number,
  dataSet: ArgosMeasurementDataSet | MeasurementDataSet,
  isLoading: boolean,
  isSaving: boolean,
  isSuccess: boolean,
  hasErrors: boolean,
  saveErrors: any,
  deleteErrors: any,
  onSave: Function,
  onDelete: Function,
  onGoBack: Function,
  directionOptions: Array<{ [Direction]: string }>,
  pedestrianDirectionOptions: Array<{ [Direction]: string }>,
  inferPortLinesFromDistanceLine: Function,
  polygonMode: boolean,
  forceLegacyEditor?: boolean,
};
const MeasurementPortLinesForm = (props: Props) => {
  const {
    instrumentType,
    measurementId,
    onSave,
    isSaving,
    saveErrors,
    directionOptions,
    pedestrianDirectionOptions,
    inferPortLinesFromDistanceLine,
    forceLegacyEditor = false,
    polygonMode,
  } = props;
  const dataSet: ArgosMeasurementDataSet | MeasurementDataSet = props.dataSet || {};
  const [portLines: PortLine[], setPortLines] = useState(undefined);
  const [distances: Distance[], setDistances] = useState(undefined);
  const [polygons: Polygon[], setPolygons] = useState(undefined);

  const measurementPortLines: PortLine[] = dataSet.portLines || [];
  const measurementDistances: Distance[] = dataSet.distances || [];
  const measurementPolygons: Polygon[] = dataSet.polygons || [];

  const currentPortLines: PortLine[] = portLines ? portLines : cloneDeep(measurementPortLines);
  const currentDistances: Distance[] = distances ? distances : cloneDeep(measurementDistances);
  const currentPolygons: Polygon[] = polygons ? polygons : cloneDeep(measurementPolygons);

  const [directions: Direction[], setDirections] = useState(undefined);
  const measurementDirections: Direction[] = dataSet.directions || [];
  const currentDirections: Direction[] = directions ? directions : cloneDeep(measurementDirections);

  const [polygonDirections: Direction[], setPolygonDirections] = useState(undefined);
  const measurementPolygonDirections: Direction[] = dataSet.directionsPedestriansCls || [];
  const currentPolygonDirections: Direction[] = polygonDirections
    ? polygonDirections
    : cloneDeep(measurementPolygonDirections);

  const directionsChanged = !isEqual(currentDirections, measurementDirections);
  const portLinesChanged = !isEqual(currentPortLines, measurementPortLines);
  const distanceLineChanged = !isEqual(currentDistances, measurementDistances);
  const polygonDirectionsChanged = !isEqual(currentPolygonDirections, measurementPolygonDirections);
  const polygonsChanged = !isEqual(currentPolygons, measurementPolygons);

  const [loadingPortLines, setLoadingPortLines] = useState(false);
  const getSaveButton = () => {
    if (!dataSet.canBeRecounted) return <FormSaveButton disabled={true} formProps={props} />;
    return dataSet.dataIsSpeedMeasured ? (
      <FormSaveButton
        disabled={
          isSaving ||
          (((currentPortLines.length < 1 && currentPolygons.length < 1) ||
            (!portLinesChanged && !directionsChanged && !distanceLineChanged)) &&
            !dataSet.dataIsStale)
        }
        formProps={props}
      />
    ) : (
      <FormSaveButton
        disabled={
          isSaving ||
          (((currentPortLines.length < 3 && currentPolygons.length < 1) ||
            (!portLinesChanged &&
              !directionsChanged &&
              !polygonsChanged &&
              !polygonDirectionsChanged)) &&
            !dataSet.dataIsStale)
        }
        formProps={props}
      />
    );
  };

  const updateDistance = useCallback(
    (newDistance: Distance) => {
      const inferPortLines =
        !isEmpty(newDistance) && !isEqual(newDistance.line, currentDistances[0].line);
      setDistances([newDistance]);
      if (isEmpty(newDistance) || inferPortLines) setPortLines([]);
      if (!inferPortLines) return;
      setLoadingPortLines(true);
      inferPortLinesFromDistanceLine({
        distanceLine: newDistance.line,
      })
        .then((response) => {
          setPortLines(response.portLines);
        })
        .finally(() => setLoadingPortLines(false));
    },
    [currentDistances, inferPortLinesFromDistanceLine]
  );

  const submitForm = () => {
    const cleanedDistanceLine =
      dataSet.dataIsSpeedMeasured &&
      currentDistances &&
      omit(currentDistances[0].line, ['absoluteCoordinates', 'name']);

    onSave(
      currentDirections.slice(0, currentPortLines.length),
      !currentPortLines
        ? undefined
        : currentPortLines.map(({ name, disabled, x1, y1, x2, y2 }) => ({
            name,
            disabled,
            x1,
            y1,
            x2,
            y2,
          })),
      !dataSet.dataIsSpeedMeasured
        ? undefined
        : currentDistances
          ? currentDistances.map(({ distance, fromPortLine, toPortLine }) => ({
              distance,
              fromPortLine,
              toPortLine,
              line: cleanedDistanceLine,
            }))
          : measurementDistances,
      polygonMode && currentPolygons && currentPolygons,
      polygonMode &&
        currentPolygonDirections &&
        currentPolygonDirections.slice(0, currentPolygons.length),
      directionOptions,
      pedestrianDirectionOptions,
    );
  };
  return (
    <>
      <Dimmer active={loadingPortLines} page>
        <Loader size="big" indeterminate>
          <T>Loading port lines.</T>
        </Loader>
      </Dimmer>
      {!dataSet.canBeRecounted && (
        <Message warning>
          <Message.Header>
            <T>Measurement cannot be recounted</T>
          </Message.Header>
          <Message.Content>
            <T>Recounting period for this measurement has passed. Changing portlines, polygons, or distance lines after this period is not allowed and will not invoke a recounting process.</T>
          </Message.Content>
        </Message>
      )}
      <Form onSubmit={submitForm}>
        <FormSuccessMessage formProps={props} />
        <EditPortLinesScreen
          measurementId={measurementId}
          instrumentType={instrumentType}
          dataSet={dataSet}
          snapshotImageUrl={dataSet.snapshot && dataSet.snapshot.url}
          snapshotImageWidth={dataSet.snapshot && dataSet.snapshot.width}
          snapshotImageHeight={dataSet.snapshot && dataSet.snapshot.height}
          directions={currentDirections}
          directionOptions={directionOptions}
          pedestrianDirectionOptions={pedestrianDirectionOptions}
          portLines={currentPortLines}
          originalPortLines={measurementPortLines}
          onUpdatedPortLines={setPortLines}
          onUpdatedDirections={setDirections}
          distances={currentDistances}
          originalDistances={measurementDistances}
          onUpdatedDistance={updateDistance}
          polygonMode={polygonMode}
          polygonDirections={currentPolygonDirections}
          polygons={currentPolygons}
          originalPolygons={measurementPolygons}
          onUpdatedPolygons={setPolygons}
          onUpdatedPolygonDirections={setPolygonDirections}
          analysisType={dataSet.dataIsSpeedMeasured ? 'speed' : 'traffic'}
          maxHeight={530}
          forceLegacyEditor={forceLegacyEditor}
          saveErrors={saveErrors}
        />
        <FormSuccessMessage formProps={props} />
        <Form.Field>{getSaveButton()}</Form.Field>
      </Form>
    </>
  );
};

export default MeasurementPortLinesForm;
