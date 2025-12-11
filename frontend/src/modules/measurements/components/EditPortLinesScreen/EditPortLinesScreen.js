//@flow
import React, { Fragment, useContext, useEffect, useMemo, useRef, useState } from 'react';
import useRefNodeSize from 'modules/app/hooks/useRefNodeSize';
import DrawableSnapshotImage from './DrawableSnapshotImage';
import { FlexContainer } from './Styled';
import type {
  ArgosMeasurementDataSet,
  Direction,
  MeasurementDataGetFilters,
  PortLine,
} from 'modules/measurements/typedefs';
import {
  ArgosAnalysisTrackObjects,
  Distance,
  MeasurementDataSample,
  Polygon,
} from 'modules/measurements/typedefs';
import { Button, Divider, Dropdown, Form, Icon, Input } from 'semantic-ui-react';
import { T, useTranslators } from 'lib/lioness';
import { CheckboxFormField } from 'modules/app/components/Checkbox';
import './style.css';
import analysisTypes from './analysisTypes';
import {
  DIRECTIONS_READABLE,
  VEHICLE_CLASSES_COUNTRY_FLAG_EUROPE,
  VEHICLE_CLASSES_COUNTRY_MAP,
} from 'lib/constants';
import { AnalysisContext } from '../../context/Analysis';
import { Lines } from '../EditPortLinesScreenV2/Lines';
import FilterBox from '../MeasurementScreen/FilterBox';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import { getConfiguration } from 'modules/auth/actionCreators';
import type { SWREntity } from 'lib/comms_v2/typeDefs';
import type { Configuration } from 'modules/auth/typedefs';
import {
  getMeasurementDataSamples,
  getMeasurementDataSetAnalysisTracks,
} from '../../actionCreators';
import ArgosAnalysisTracksDrawer from '../ArgosAnalysisTracksDrawer';
import { getInterval, utcToDate } from 'i18n/util';
import _ from 'lodash';
import LoadingSpinner from 'modules/app/components/LoadingSpinner';
import TimeRangeSlider from 'modules/measurements/components/TimeRangeSlider';
import { ErrorMessage } from 'modules/app/components/StatusMessages';
import CrudBaseErrorMessage from 'modules/app/components/CrudStatusMessages/CrudBaseErrorMessage';

type Props = {
  instrumentType: string,
  measurementId: number,
  dataSet: ArgosMeasurementDataSet,
  snapshotImageUrl: string,
  snapshotImageWidth: number,
  snapshotImageHeight: number,
  directions: Direction[],
  directionOptions: Array<{ [Direction]: string }>,
  pedestrianDirectionOptions: Array<{ [Direction]: string }>,
  portLines: PortLine[],
  originalPortLines: PortLine[],
  onUpdatedPortLines: (PortLine[]) => void,
  onUpdatedDirections: (Direction[]) => void,
  distances: Distance[],
  originalDistances: Distance[],
  onUpdatedDistance: (Distance) => void,
  polygonDirections: Direction[],
  polygons: Polygon[],
  originalPolygons: Polygon[],
  onUpdatedPolygons: (Polygon[]) => void,
  onUpdatedPolygonDirections: (Direction[]) => void,
  maxHeight?: number,
  analysisType: string,
  forceLegacyEditor?: boolean,
  polygonMode: boolean,
  saveErrors: any,
};
// TODO: Bug: Disabling a portline and then hitting the reset button (in both
//  drawer versions) causes directions to shift one cell upwards. Something is
//  wrong with how directions are being managed. Low priority though
const EditPortLinesScreen = (props: Props) => {
  const {
    instrumentType,
    measurementId,
    dataSet,
    snapshotImageUrl,
    snapshotImageWidth = 640,
    snapshotImageHeight = 480,
    directions = [],
    directionOptions,
    pedestrianDirectionOptions,
    portLines = [],
    originalPortLines = [],
    onUpdatedPortLines,
    onUpdatedDirections,
    distances = [],
    originalDistances = [],
    onUpdatedDistance,
    polygonDirections,
    polygons = [],
    originalPolygons = [],
    onUpdatedPolygons,
    onUpdatedPolygonDirections,
    maxHeight,
    analysisType,
    forceLegacyEditor = false,
    polygonMode,
    saveErrors,
  } = props;

  const analysisContext = useContext(AnalysisContext);
  const [ref, size] = useRefNodeSize();
  const { t } = useTranslators();

  const linesAppBarRef: { current: HTMLElement } = useRef();
  const appbarOffset = linesAppBarRef.current?.offsetHeight || 0;

  const configurationEntity: SWREntity<Configuration> = useGlobalSWR(getConfiguration());
  const configuration: Configuration = configurationEntity.data || {};

  const snapShotImageRatio = snapshotImageWidth / snapshotImageHeight;
  const defaultWidth = size.width || snapshotImageWidth;
  const defaultHeight = defaultWidth / snapShotImageRatio;
  const useMaxHeight = maxHeight && maxHeight < defaultHeight;
  const height = useMaxHeight ? maxHeight : defaultHeight;
  const width = useMaxHeight ? maxHeight * snapShotImageRatio : defaultWidth;

  const [directionNames, setDirectionNames] = useState(
    directionOptions ? null : portLines.map((p) => p.name)
  );
  const [directionNamesPedestrians] = useState(
    pedestrianDirectionOptions ? null : polygons.map((p) => p.name)
  );

  let directionsCopy = _.cloneDeep(directions);
  const portLinesWithDirections = portLines.map(({ directionName, name, ...p }, i) => {
    const direction = portLines[i].disabled ? null : directionsCopy ? directionsCopy.shift() : null;
    return {
      directionName: direction,
      name,
      ...p,
    };
  });
  const directionDropDownOptions = Object.entries(DIRECTIONS_READABLE)
    .map((e) => ({
      key: e[0],
      value: e[0],
      text:
        directionOptions && _.has(directionOptions, e[0])
          ? `${directionOptions[e[0]]} (${t(e[1])})`
          : t(e[1]),
    }))
    .filter((option) => (directionOptions ? _.has(directionOptions, option.key) : true));

  let polygonDirectionsCopy = _.cloneDeep(polygonDirections);
  const polygonsWithDirections = polygons.map(({ name, ...p }) => {
    const direction = polygonDirectionsCopy ? polygonDirectionsCopy.shift() : null;
    return {
      directionName: direction,
      name,
      ...p,
    };
  });
  const polygonDirectionDropDownOptions = Object.entries(DIRECTIONS_READABLE)
    .map((e) => ({
      key: e[0],
      value: e[0],
      text:
        pedestrianDirectionOptions && _.has(pedestrianDirectionOptions, e[0])
          ? `${pedestrianDirectionOptions[e[0]]} (${t(e[1])})`
          : t(e[1]),
    }))
    .filter((option) =>
      pedestrianDirectionOptions ? _.has(pedestrianDirectionOptions, option.key) : true
    );

  useEffect(() => {
    // Only run this effect if directionOptions and portLinesWithDirections are available
    if (directionOptions && portLinesWithDirections.length) {
      let filteredDirections = [...directions];

      const updatedPortLines = portLinesWithDirections.map((portline) => {
        if (portline.directionName && directions.includes(portline.directionName)) {
          if (!directionOptions[portline.directionName]) {
            // Remove direction from filteredDirections if not found in directionOptions
            filteredDirections = filteredDirections.filter(
              (direction) => direction !== portline.directionName
            );

            // Return a new portline object with updated properties
            return {
              ...portline,
              disabled: true,
              directionName: null,
            };
          }
        }
        return portline; // Return unchanged portline if no updates
      });

      onUpdatedPortLines(updatedPortLines);
      onUpdatedDirections(filteredDirections);
    }
  }, [directionOptions]);

  const PortLinesToggles = () => {
    return portLinesWithDirections.map((line, i) => {
      // noinspection RequiredAttributes,HtmlUnknownAttribute
      return (
        <Form.Field
          className="checkbox-field"
          style={{ gap: '20px', minHeight: '38px' }}
          key={'line_' + i}
        >
          <div style={{ display: 'flex', alignItems: 'center', flex: '0 0 auto', width: '25%' }}>
            <div style={{ width: '80%' }}>
              <label htmlFor={'line_' + i}>
                <T>Line</T> {line.name}
              </label>
            </div>
            <CheckboxFormField
              toggle={true}
              name={'line_' + i}
              disabled={false}
              value={!line.disabled}
              onChange={() => {
                const lines = portLinesWithDirections.map((line, index) => {
                  if (index === i) {
                    line.disabled = !line.disabled;
                  }
                  return line;
                });
                onUpdatedDirections(
                  lines.filter((line) => !line.disabled).map(({ directionName }) => directionName)
                );
                onUpdatedPortLines(lines.map(({ directionName, ...lineAttrs }) => lineAttrs));
              }}
              label={''}
            />
          </div>
          {!line.disabled && (
            <>
              <Dropdown
                fluid
                selection
                selectOnBlur={false}
                options={directionDropDownOptions}
                value={line.directionName || ''}
                onChange={(e, data) => {
                  const lines = portLinesWithDirections.map((line, index) => {
                    if (index === i) {
                      line.directionName = data.value;
                    }
                    return line;
                  });
                  onUpdatedDirections(
                    lines.filter((line) => !line.disabled).map(({ directionName }) => directionName)
                  );
                  if (directionOptions) {
                    onUpdatedPortLines(lines.map(({ directionName, ...lineAttrs }) => lineAttrs));
                  }
                }}
              />
              {directionNames && (
                <Input
                  defaultValue={directionNames[i]}
                  onBlur={() => {
                    const lines = portLinesWithDirections.map((p, index) => {
                      p.name = directionNames[index];
                      return p;
                    });
                    onUpdatedPortLines(lines.map(({ directionName, ...lineAttrs }) => lineAttrs));
                  }}
                  onChange={(e, data) => {
                    setDirectionNames((prevState) => {
                      prevState[i] = data.value;
                      return prevState;
                    });
                  }}
                />
              )}
            </>
          )}
        </Form.Field>
      );
    });
  };
  const PedestrianPolygonNameInputs = () => {
    return !polygonMode
      ? []
      : polygonsWithDirections.map((polygon, i) => {
          // noinspection HtmlUnknownAttribute
          return (
            <Form.Field
              className="checkbox-field"
              style={{ gap: '20px', minHeight: '38px' }}
              key={'polygon_' + i}
            >
              <div
                style={{ display: 'flex', alignItems: 'center', flex: '0 0 auto', width: '25%' }}
              >
                <div style={{ width: '80%' }}>
                  <label htmlFor={'polygon_' + i}>
                    <T>Line</T>&nbsp;
                    <T>Pedestrian Polygon</T> {polygon.name}
                  </label>
                </div>
              </div>
              <Dropdown
                fluid
                selection
                selectOnBlur={false}
                options={polygonDirectionDropDownOptions}
                value={polygon.directionName || ''}
                onChange={(e, data) => {
                  const polygons = polygonsWithDirections.map((polygon, index) => {
                    if (index === i) {
                      polygon.directionName = data.value;
                    }
                    return polygon;
                  });
                  onUpdatedPolygonDirections(polygons.map(({ directionName }) => directionName));
                  if (pedestrianDirectionOptions) {
                    onUpdatedPolygons(polygons.map(({ directionName, ...lineAttrs }) => lineAttrs));
                  }
                }}
              />
              {directionNamesPedestrians && (
                <Input
                  value={polygon.name}
                  onChange={(e, data) => {
                    const polygonsWithUpdatedNames = polygons.map((polygon: Polygon, index) => {
                      if (index === i) polygon.name = data.value;
                      return polygon;
                    });
                    onUpdatedPolygons(polygonsWithUpdatedNames);
                  }}
                />
              )}
            </Form.Field>
          );
        });
  };

  const PortLinesLengthInputs = () => {
    const maxLines = analysisTypes[analysisType].linesCount;
    const portLinesInputs = portLinesWithDirections.map((line, i) => {
      if (i >= maxLines) return false;
      // noinspection HtmlUnknownAttribute
      return (
        <Form.Field
          className="checkbox-field"
          style={{ gap: '20px', minHeight: '38px' }}
          key={'line_' + i}
        >
          <div style={{ display: 'flex', alignItems: 'center', flex: '0 0 auto', width: '20%' }}>
            <div style={{ width: '80%' }}>
              <label htmlFor={'line_' + i}>
                <T>Line</T> {line.name}
              </label>
            </div>
          </div>
          {!line.disabled && (
            <>
              <Dropdown
                fluid
                selection
                style={{ maxWidth: '35%' }}
                options={directionDropDownOptions}
                value={line.directionName || ''}
                onChange={(e, data) => {
                  const lines = portLinesWithDirections.map((line, index) => {
                    if (index === i) {
                      line.directionName = data.value;
                    }
                    return line;
                  });
                  onUpdatedDirections(lines.map(({ directionName }) => directionName));
                }}
              />
              {directionNames && (
                <Input
                  defaultValue={directionNames[i]}
                  style={{ maxWidth: '35%' }}
                  onBlur={() => {
                    const lines = portLinesWithDirections.map((p, index) => {
                      p.name = directionNames[index];
                      return p;
                    });
                    onUpdatedPortLines(lines.map(({ directionName, ...lineAttrs }) => lineAttrs));
                  }}
                  onChange={(e, data) => {
                    setDirectionNames((prevState) => {
                      prevState[i] = data.value;
                      return prevState;
                    });
                  }}
                />
              )}
            </>
          )}
        </Form.Field>
      );
    });
    const distanceLineInput = distances.map((distanceLine: Distance, i) => {
      // noinspection HtmlUnknownAttribute
      return (
        <Form.Field
          className="checkbox-field"
          style={{ gap: '20px', minHeight: '38px' }}
          key={'line_' + i}
        >
          <div style={{ display: 'flex', alignItems: 'center', flex: '0 0 auto', width: '20%' }}>
            <div style={{ width: '80%' }}>
              <label htmlFor={'line_' + i}>
                <T>Distance Line Length</T>
              </label>
            </div>
          </div>
          <>
            <Input
              type="number"
              step="0.01"
              value={distanceLine?.distance ? distanceLine.distance / 100 : ''}
              name={'line_' + i}
              autoComplete="none"
              disabled={false}
              onChange={(event) => {
                const value = event.target.value;
                onUpdatedDistance({
                  ...distanceLine,
                  distance: parseFloat(value) * 100, // Parsing the value to handle decimals
                });
              }}
              style={{ maxWidth: 80 }}
            />
            <div style={{ paddingLeft: 10, paddingTop: 8 }}>
              <label htmlFor={'line_' + i}>
                <T>m</T>
              </label>
            </div>
          </>
        </Form.Field>
      );
    });
    return [distanceLineInput, ...portLinesInputs];
  };

  const getOptions = () => {
    return analysisType === 'speed' ? (
      <div className="portline-options-container">{PortLinesLengthInputs()}</div>
    ) : (
      <div className="portline-options-container">
        {[
          <Fragment key={'portline_errors'}>{getPortlinesSectionErrorMessages()}</Fragment>,
          ...PortLinesToggles(),
          <Divider key={'toggles_divider'} />,
          <Fragment key={'pedestrian_polygon_errors'}>
            {getPedestrianSectionErrorMessages()}
          </Fragment>,
          ...(polygonMode ? PedestrianPolygonNameInputs() : []),
        ]}
      </div>
    );
  };

  const mapPortlinesNames = (portLines: PortLine[]) =>
    portLines.map(({ name, ...p }, i) => ({
      ...p,
      name,
    }));

  /*Filter box logic*/
  const availableVehicleClasses = useMemo(
    () =>
      dataSet &&
      VEHICLE_CLASSES_COUNTRY_MAP[_.get(dataSet, 'country', VEHICLE_CLASSES_COUNTRY_FLAG_EUROPE)],
    [dataSet]
  );

  const [showTracks, setShowTracks] = useState(false);

  // Limit set to 1 to avoid getting a lot of results and re-rendering the analysis tracks canvas...
  const [analysisTracksFilters: MeasurementDataGetFilters, setAnalysisTracksFilters] = useState({
    start: undefined,
    end: undefined,
    vehicleClasses: availableVehicleClasses || [],
  });

  const analysisTracksEntity: SWREntity<ArgosAnalysisTrackObjects> = useGlobalSWR(
    getMeasurementDataSetAnalysisTracks(
      dataSet.id,
      measurementId,
      instrumentType,
      analysisTracksFilters
    )
  );
  const analysisTracks: ArgosAnalysisTrackObjects = analysisTracksEntity.data || [];

  const measurementDataEntity: SWREntity<MeasurementDataSample[]> = useGlobalSWR(
    getMeasurementDataSamples(measurementId, instrumentType, {
      vehicleClasses: analysisTracksFilters.vehicleClasses,
    })
  );

  const onChangeVehicleClasses = (
    _,
    data: {
      value: Array<*>,
    }
  ) =>
    data.value.length &&
    setAnalysisTracksFilters({ ...analysisTracksFilters, vehicleClasses: data.value, offset: 0 });
  /*Filter box logic end*/

  /*Error Handling*/
  const getDirectionErrorField = (errors, field) => {
    if (!errors) return null;

    const firstKey = Object.keys(errors)[0];
    const firstError = errors[firstKey];

    return firstError.hasOwnProperty(field) ? firstError[field] : firstError[0][field];
  };

  const prepareErrorMessage = (
    directionErrorCode: string,
    directionErrorMessage: string,
    dataTypeErrorMessage: string,
    dataType: 'portline' | 'polygon'
  ) => {
    let form_error_message;
    if (directionErrorCode === 'null') {
      form_error_message = `Each ${dataType} direction must be defined`;
    } else if (directionErrorCode === 'unique') {
      form_error_message = `Each ${dataType} direction must be unique in the set`;
    } else {
      form_error_message = directionErrorMessage || 'Unable to Save';
    }

    return (
      <>
        {dataTypeErrorMessage && (
          <CrudBaseErrorMessage
            statusError={dataTypeErrorMessage}
            defaultText={t('Unknown error')}
          />
        )}
        {directionErrorCode && <ErrorMessage content={<T>{form_error_message}</T>} />}
      </>
    );
  };

  const getPortlinesSectionErrorMessages = () => {
    const code = getDirectionErrorField(saveErrors.directions, 'code');
    const message = getDirectionErrorField(saveErrors.directions, 'message');
    if (!code && !saveErrors.portLines) return;
    return prepareErrorMessage(code, message, saveErrors.portLines, 'portline');
  };

  const getPedestrianSectionErrorMessages = () => {
    const code = getDirectionErrorField(saveErrors.directionsPedestriansCls, 'code');
    const message = getDirectionErrorField(saveErrors.directionsPedestriansCls, 'message');
    if (!code) return;
    return prepareErrorMessage(code, message, null, 'polygon');
  };
  /*Error Handling End*/

  const onTimelineSliderDragEnd = (min: number, max: number) => {
    const newDates = {
      start: new Date(min).toISOString(),
      end: new Date(max).toISOString(),
    };
    min &&
      max &&
      !_.isEqual(analysisTracksFilters, { ...analysisTracksFilters, ...newDates }) &&
      setAnalysisTracksFilters({ ...analysisTracksFilters, ...newDates });
  };

  const dataStart = measurementDataEntity?.data?.[0]?.[0];
  const dataEnd =
    measurementDataEntity?.data?.[measurementDataEntity.data.length - 1]?.[
      measurementDataEntity.data[measurementDataEntity.data.length - 1].length - 1
    ];

  return (
    <FlexContainer ref={ref} className="portline-wrapper">
      {measurementDataEntity.data && (
        <div className={'track-controls-base'} style={{ width: width }}>
          {showTracks && (
            <FilterBox
              heading={null}
              filters={analysisTracksFilters}
              vehicleClasses={availableVehicleClasses}
              onChangeVehicleClasses={onChangeVehicleClasses}
              configuration={configuration}
              isLoadingConfiguration={configurationEntity.isLoading}
              fullWidth={true}
            />
          )}
          <div className={'track-controls-wrapper'}>
            <div className={'track-controls-holder'}>
              <div style={{ flexGrow: 1 }}>
                <TimeRangeSlider
                  dataStart={dataStart}
                  dataEnd={dataEnd}
                  width={width - 110}
                  chartHeader={t('Scroll Tracks')}
                  initialMin={utcToDate(dataStart).getTime()}
                  initialMax={utcToDate(dataStart).getTime() + getInterval(120, 'minute')}
                  minRange={getInterval(30, 'minute')}
                  maxRange={getInterval(2, 'hour')}
                  onDragEnd={onTimelineSliderDragEnd}
                  dataSeriesName={t('Total Counted Objects')}
                  dataSeries={measurementDataEntity.data}
                  disabled={!showTracks}
                />
              </div>
              <div style={{ flexGrow: 1, display: 'flex', justifyContent: 'end' }}>
                <div>
                  <h4 className={'track-controls-section-heading'} style={{ whiteSpace: 'nowrap' }}>
                    <T>Show Tracks</T>
                  </h4>
                  <div className={'track-controls-section-content'}>
                    <Button
                      className={'track-control-action-button'}
                      size={'tiny'}
                      primary={showTracks}
                      onClick={(e) => {
                        e.preventDefault();
                        setShowTracks(!showTracks);
                      }}
                    >
                      <Icon className={'action-icon'} name={showTracks ? 'eye' : 'eye slash'} />
                    </Button>
                  </div>
                  {analysisTracksEntity.isLoading && (
                    <div className={'track-controls-section-content'} style={{ marginTop: 16 }}>
                      <LoadingSpinner loaderContent={'Loading tracks'} />
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
      <div style={{ width }}>
        {!forceLegacyEditor && polygonMode ? (
          <div style={{ position: 'relative' }}>
            <Lines
              analysis={analysisContext.analysis}
              portLines={_.cloneDeep(portLinesWithDirections)}
              originalPortLines={_.cloneDeep(originalPortLines)}
              onUpdatedPortLines={(portLines: PortLine[]) => {
                onUpdatedPortLines(mapPortlinesNames(portLines));
                setDirectionNames(directionOptions ? null : portLines.map((p) => p.name));
              }}
              polygons={_.cloneDeep(polygons)}
              originalPolygons={_.cloneDeep(originalPolygons)}
              onUpdatedPolygons={onUpdatedPolygons}
              analysisSnapshotImageName={snapshotImageUrl && snapshotImageUrl}
              width={width}
              height={height}
              appBarRef={linesAppBarRef}
              analysisTracks={analysisTracks}
              showTracks={showTracks}
            />
          </div>
        ) : (
          <div style={{ position: 'relative' }}>
            {showTracks && (
              <ArgosAnalysisTracksDrawer
                width={width}
                height={height}
                appbarOffset={appbarOffset}
                analysisTracks={analysisTracks}
                drawPoints={false}
              />
            )}
            <DrawableSnapshotImage
              portLines={_.cloneDeep(portLinesWithDirections)}
              originalPortLines={_.cloneDeep(originalPortLines)}
              analysisType={analysisType}
              snapshotImage={snapshotImageUrl}
              width={width}
              height={height}
              onUpdatedPortLines={(portLines: PortLine[]) => {
                onUpdatedPortLines(mapPortlinesNames(portLines));
                setDirectionNames(directionOptions ? null : portLines.map((p) => p.name));
              }}
              distances={_.cloneDeep(distances)}
              originalDistance={_.cloneDeep(originalDistances[0])}
              onUpdatedDistance={onUpdatedDistance}
            />
          </div>
        )}

        {getOptions()}
      </div>
    </FlexContainer>
  );
};

export default EditPortLinesScreen;
