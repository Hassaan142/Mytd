//@flow
import React from 'react';
import PropTypes from 'prop-types';
import Grid from '@material-ui/core/Grid';
import { withStyles } from '@material-ui/core/styles';
import { AnalysisContext } from '../../context/Analysis';
import { clearAllBodyScrollLocks } from 'body-scroll-lock';
import { T } from 'lib/lioness';
import analysisTypes from '../../analysisTypes';
import AppBar from '@material-ui/core/AppBar';
import Toolbar from '@material-ui/core/Toolbar';
import CommuteIcon from '@material-ui/icons/Commute';
import PersonIcon from '@material-ui/icons/PersonAdd';
import analysisConfig from '../../analysisConfig';
import { Button, Popup } from 'semantic-ui-react';
import { cloneDeep, isEqual } from 'lodash';
import type { Polygon } from '../../typedefs';
import { NewPolygonDrawer } from './NewPolygonDrawer';

const styles = {
  content: {
    paddingLeft: 40,
    paddingRight: 40,
  },
  button: {
    width: 64,
    height: 64,
    padding: 0,
  },
  icon: {
    width: 64,
    height: 64,
  },
  title: {
    marginLeft: 15,
    marginTop: 6,
  },
  appBar: {
    backgroundColor: '#fff',
    // position: 'fixed',
    position: 'sticky',
    // top: 0,
    alignItems: 'center',
    zIndex: 9,
    width: '100%',
  },
  container: {
    position: 'relative',
    margin: 'auto',
  },
  objectTypesContainer: {
    position: 'absolute',
    bottom: 75,
    paddingRight: 25,
  },
  bottomMenu: {
    position: 'fixed',
    bottom: 3,
    zIndex: 11,
    width: '100%',
  },
};

class LinesWrapper extends React.Component {
  constructor(props) {
    super(props);

    this.state = {
      countingLines: null,
      submittedLines: false,
    };
  }

  componentDidMount() {
    this.context.setFromMeasurementDataset(this.props.portLines, this.props.polygons, {
      snapshotImageName: this.props.analysisSnapshotImageName,
    });
  }

  componentDidUpdate(prevProps) {
    if (
      (!isEqual(prevProps.polygons, this.props.polygons) ||
        !isEqual(prevProps.portLines, this.props.portLines)) &&
      (this.props.polygons || this.props.portLines)
    ) {
      this.context.setFromMeasurementDataset(
        cloneDeep(this.props.portLines),
        cloneDeep(this.props.polygons),
        {
          snapshotImageName: this.props.analysisSnapshotImageName,
          submittedLines: this.state.submittedLines,
        }
      );
      // this.context.setTempPolygons(cloneDeep(this.context.analysis.polygons));
    }
  }

  componentWillUnmount() {
    clearAllBodyScrollLocks();
  }

  getCountingLines = () => {
    return this.state.countingLines || [];
  };
  setCountingLines = (lines) => {
    this.setState({ countingLines: lines });
  };
  canDrawVehiclePolygon = () => {
    if (this.props.analysis.vehiclesCounting === false) {
      return false;
    }

    const polygons = this.context.tempPolygons;
    const vehiclePolygons = polygons
      ? polygons.filter(function (polygon) {
          return polygon.type === analysisConfig.vehiclesPolygonType;
        })
      : [];

    return vehiclePolygons.length === 0;
  };

  handleSubmit = (event) => {
    event.preventDefault();

    const countingLines = this.getCountingLines();
    if (this.props.analysis.type === analysisTypes.speed.name && countingLines.length > 0) {
      this.context.updateAnalysisStateField('countingLines', [countingLines[0]]);
    } else {
      // prevent referencing to the original array
      const polygons = this.context.tempPolygons;

      let vehicleCountingLines = [];
      // todo@sb: remove this replacement ASAP
      // or at least remove changing countingLines
      polygons.forEach(function (polygon) {
        if (polygon.type === analysisConfig.vehiclesPolygonType) {
          vehicleCountingLines = polygon.port_lines;
        }
      });

      this.context.partialUpdateAnalysis({
        countingLines: vehicleCountingLines,
        polygons: polygons,
      });
      this.context.setForcePolygonRender(true);
      this.updateMeasurementData(vehicleCountingLines, polygons);
      this.setState({ ...this.state, submittedLines: true });
      // To avoid temp polygons from being overridden
      // this.context.setTempPolygons([...polygons]);
    }
  };
  updateMeasurementData = (countingLines, polygons) => {
    // Context state update is not completed by this point, so we're using data from this function instead
    // of extracting from analysisContext
    const measurementDataset = this.context.getMeasurementDataset(countingLines, polygons);
    this.props.onUpdatedPortLines(measurementDataset.portLines);
    this.props.onUpdatedPolygons(measurementDataset.polygons);
  };

  resetModifications = () => {
    this.context.setFromMeasurementDataset(
      this.props.originalPortLines,
      this.props.originalPolygons,
      {
        forceInitial: true,
      }
    );
    this.props.onUpdatedPortLines(this.props.originalPortLines);
    this.props.onUpdatedPolygons(this.props.originalPolygons);
  };

  clearLines = () => {
    this.setState({ countingLines: [], submittedLines: false });
    this.context.updateAnalysisStateField('polygons', []);
    this.context.setTempPolygons([]);

    this.props.onUpdatedPortLines([]);
    this.props.onUpdatedPolygons([]);
  };

  stripPolygonData = (originalPolygon: Polygon) => {
    const polygon = cloneDeep(originalPolygon);
    delete polygon.canvasObject;
    if (polygon.points)
      polygon.points = polygon.points.map((point) => ({ rx: point.rx, ry: point.ry }));
    if (polygon.port_lines)
      polygon.port_lines = polygon.port_lines.map(
        ({ distance, description, disabled, x, y, x1, y1, ...portLine }) => {
          return portLine;
        }
      );
    return polygon;
  };

  arePolygonsModified = () => {
    if (
      !this.context.tempPolygons.length ||
      isEqual(this.context.tempPolygons, this.context.analysis.polygons)
    ) {
      return false;
    }
    const tempPolygons = this.context.tempPolygons.map((polygon: Polygon) => {
      return this.stripPolygonData(polygon);
    });
    const analysisPolygons = this.context.getPolygons().map((polygon: Polygon) => {
      return this.stripPolygonData(polygon);
    });

    return !isEqual(tempPolygons, analysisPolygons);
  };

  getPolygons = () => {
    const tempPolygons = this.context.tempPolygons;
    if (tempPolygons.length > 0) {
      return tempPolygons;
    }
    return cloneDeep(this.props.analysis.polygons);
  };
  // TODO: Reset and save buttons behave weirdly due to a big mismatch between measurement polygons and context polygons
  //  data. Need to be fixed
  render() {
    const { classes } = this.props;
    return (
      <>
        {this.props.analysis.type === 'traffic' && (
          <AppBar ref={this.props.appBarRef} className={classes.appBar}>
            <Toolbar>
              {this.canDrawVehiclePolygon() && (
                <Popup
                  content={<T>Add a Vehicle Polygon</T>}
                  trigger={
                    <Button
                      type={'button'}
                      circular
                      icon
                      size={'small'}
                      color={
                        this.context.getSelectedPolygonType() === analysisConfig.vehiclesPolygonType
                          ? 'green'
                          : 'grey'
                      }
                      onClick={() =>
                        this.context.getSelectedPolygonType() === analysisConfig.vehiclesPolygonType
                          ? this.context.setSelectedPolygonType(null)
                          : this.context.setSelectedPolygonType(analysisConfig.vehiclesPolygonType)
                      }
                    >
                      <CommuteIcon fontSize={'medium'} />
                    </Button>
                  }
                />
              )}
              {this.props.analysis.pedestrianCounting && (
                <Popup
                  content={<T>Add a Pedestrian Polygon</T>}
                  trigger={
                    <Button
                      type={'button'}
                      circular
                      size={'small'}
                      icon
                      color={
                        this.context.getSelectedPolygonType() ===
                        analysisConfig.pedestriansPolygonType
                          ? 'green'
                          : 'grey'
                      }
                      onClick={() =>
                        // TODO: Causes error if you disable drawing after putting in one point.
                        this.context.getSelectedPolygonType() ===
                        analysisConfig.pedestriansPolygonType
                          ? this.context.setSelectedPolygonType()
                          : this.context.setSelectedPolygonType(
                              analysisConfig.pedestriansPolygonType
                            )
                      }
                    >
                      <PersonIcon fontSize={'medium'} />
                    </Button>
                  }
                />
              )}
            </Toolbar>
          </AppBar>
        )}
        <Grid
          container
          spacing={0}
          direction="row"
          alignItems="center"
          justifyContent="center"
          style={{ backgroundColor: '#f8f8f8' }}
        >
          <Grid
            item
            xs={12}
            style={{
              marginRight: 5,
              marginLeft: 5,
            }}
          >
            <div
              className={classes.container}
              style={{
                width: this.props.width,
                height: this.props.height,
                backgroundImage: 'url(' + this.context.analysis.snapshotImage + ')',
                backgroundSize: '100% 100%',
              }}
            >
              <NewPolygonDrawer
                analysis={this.props.analysis}
                polygons={this.getPolygons()}
                setCountingLines={this.setCountingLines}
                points={this.getCountingLines()}
                width={this.props.width}
                height={this.props.height}
                imgUrl={this.context.analysis.snapshotImage}
                analysisTracks={this.props.analysisTracks}
                showTracks={this.props.showTracks}
              />
            </div>
          </Grid>
        </Grid>
        <div style={{ width: '100%', paddingTop: '8px', paddingRight: '8px', margin: 'auto' }}>
          <Popup
            content={<T>Save Modifications</T>}
            trigger={
              <Button
                type={'button'}
                floated="right"
                circular
                color="green"
                icon="save"
                onClick={this.handleSubmit}
                disabled={this.context.getOverlappingPolygons() || !this.arePolygonsModified()}
              />
            }
          />
          <Popup
            content={<T>Clear all lines.</T>}
            trigger={
              <Button
                type={'button'}
                floated="right"
                circular
                color="red"
                icon="trash alternate"
                onClick={this.clearLines}
              />
            }
          />
          {(!!this.context.analysis.countingLines || !!this.context.analysis.polygons) && (
            <Popup
              content={<T>Reset to initial state.</T>}
              trigger={
                <Button
                  type={'button'}
                  floated="right"
                  circular
                  color="blue"
                  icon="undo alternate"
                  onClick={this.resetModifications}
                />
              }
            />
          )}
        </div>
      </>
    );
  }
}

LinesWrapper.propTypes = {
  classes: PropTypes.object,
  analysis: PropTypes.object,
  portLines: PropTypes.array,
  originalPortLines: PropTypes.array,
  onUpdatedPortLines: PropTypes.func,
  polygons: PropTypes.array,
  originalPolygons: PropTypes.array,
  onUpdatedPolygons: PropTypes.func,
  analysisSnapshotImageName: PropTypes.string,
  width: PropTypes.number,
  height: PropTypes.number,
  appBarRef: PropTypes.object,
  analysisTracks: PropTypes.array,
  showTracks: PropTypes.bool,
};

LinesWrapper.contextType = AnalysisContext;

const Lines = withStyles(styles)(LinesWrapper);

export { Lines };
