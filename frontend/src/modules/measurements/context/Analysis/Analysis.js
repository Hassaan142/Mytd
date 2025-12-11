//@flow
import React, { Component } from 'react';
import { fetchImage } from 'lib/fetch';
import analysisTypes from '../../analysisTypes';
import type { Polygon, PortLine } from '../../typedefs';
import { isEqual } from 'lodash';

export const AnalysisContext = React.createContext({});

type SetFromMeasurementDatasetKwargs = {
  snapshotImageName: string,
  forceInitial: boolean,
  submittedLines: boolean,
};

export class AnalysisProvider extends Component {
  componentDidUpdate(prevProps: Readonly<ProviderProps>, prevState) {
    prevState.analysis.snapshotImageName !== this.state.analysis.snapshotImageName &&
      this.state.getAndUpdateAnalysisImage();
  }

  initialAnalysisValues = {
    snapshotImage: null,
    snapshotImageName: null,
    countingLines: [],
    polygons: [],
    type: analysisTypes.traffic.name,
    pedestrianCounting: true,
    vehiclesCounting: true,
  };

  clearAnalysisFormState = () => {
    this.setState({
      loading: false,
      form_errors: [],
      form_errors_values: [],
      analysis: { ...this.initialAnalysisValues },
    });
  };

  state = {
    importedDatasetFromMeasurement: false,
    analyses: [],
    form_errors: [],
    form_errors_values: [],
    loading: false,
    hasOverlappingPolygons: false,
    forcePolygonRender: false,
    // store drawing polygons while analysis is not saved
    tempPolygons: [],
    analysis: { ...this.initialAnalysisValues },
    clearAnalysisFormState: this.clearAnalysisFormState,
    runningAnalysis: null,
    lastFinishedAnalysis: null,
    selectedDrawingPolygonType: null,
    partialUpdateAnalysis: partialAnalysis => {
      this.setState({ analysis: { ...this.state.analysis, ...partialAnalysis } });
    },
    updateAnalysisStateField: (name, value) => {
      let analysis = { ...this.state.analysis };
      analysis[name] = value;
      this.setState({ analysis });
    },

    getSelectedPolygonType: () => {
      return this.state.selectedDrawingPolygonType;
    },
    setSelectedPolygonType: type => {
      this.setState({ selectedDrawingPolygonType: type });
    },
    setForcePolygonRender: value => {
      this.setState({ forcePolygonRender: value });
    },
    getForcePolygonRender: () => {
      return this.state.forcePolygonRender;
    },

    getPolygons: () => {
      return this.state.analysis.polygons;
    },

    setTempPolygons: polygons => {
      this.setState({ tempPolygons: polygons });
    },
    getOverlappingPolygons: () => {
      return this.state.hasOverlappingPolygons;
    },
    setOverlappingPolygons: value => {
      this.setState({ hasOverlappingPolygons: value });
    },

    getAndUpdateAnalysisImage: () => {
      fetchImage(this.state.analysis.snapshotImageName)
        .then(data => {
          this.state.partialUpdateAnalysis({ snapshotImage: data });
        });
    },

    /** Adapter Functions */
    mapPointsMeasurementToAnalysis: (portLine: PortLine) => {
      return { rx: portLine.x1, ry: portLine.y1, rx1: portLine.x2, ry1: portLine.y2 };
    },
    mapPointsAnalysisToMeasurement: portLine => {
      return { x1: portLine.rx, y1: portLine.ry, x2: portLine.rx1, y2: portLine.ry1 };
    },
    getPointsFromPortLines: (portLines: PortLine[]) =>
      portLines.map((portLine: PortLine) => {
        return {
          rx: portLine.x1,
          ry: portLine.y1,
        };
      }),
    getRemainingPortLineData: (
      portLine: PortLine,
      keepDisabled: boolean = true,
      keepDirectionName: boolean = true
    ) => {
      return {
        ...(portLine.name ? { name: portLine.name } : {}),
        ...(portLine.description ? { description: portLine.description } : {}),
        ...(portLine.distance ? { distance: portLine.distance } : {}),
        ...(keepDisabled && portLine.disabled ? { disabled: portLine.disabled } : {}),
        ...(keepDirectionName && portLine.directionName
          ? { directionName: portLine.directionName }
          : {}),
      };
    },

    /** Update Dataset From Measurement Or State Data */
    setFromMeasurementDataset: (
      portLines: PortLine[],
      polygons: Polygon[],
      kwargs: SetFromMeasurementDatasetKwargs
    ) => {
      const { snapshotImageName, forceInitial, submittedLines: recentlySaved = false } = kwargs;
      if (!portLines.length && !polygons.length) {
        return;
      }

      const countingLinesToSet =
        portLines &&
        portLines.map((portLine: PortLine) => {
          return {
            ...this.state.mapPointsMeasurementToAnalysis(portLine),
            ...this.state.getRemainingPortLineData(portLine),
          };
        });

      const polygonsToSet = polygons && [
        ...(portLines.length
          ? [
              {
                name: '',
                type: 'vehicles',
                points: portLines.map((portLine: PortLine) => {
                  return {
                    rx: portLine.x1,
                    ry: portLine.y1,
                  };
                }),
                port_lines: countingLinesToSet,
              },
            ]
          : []),
        ...polygons.map((polygon: Polygon) => ({
          name: polygon.name,
          type: polygon.type,
          points: this.state.getPointsFromPortLines(polygon.portLines),
          port_lines: polygon.portLines.map((portLine: PortLine) => {
            return {
              ...this.state.mapPointsMeasurementToAnalysis(portLine),
              ...this.state.getRemainingPortLineData(portLine),
            };
          }),
        })),
      ];

      // Partial update objects
      const importedDatasetPartialObject = this.state.importedDatasetFromMeasurement
        ? {}
        : { importedDatasetFromMeasurement: true };

      const snapshotImageNamePartialObject = snapshotImageName
        ? !this.state.analysis.snapshotImageName ||
          this.state.analysis.snapshotImageName !== snapshotImageName
          ? { snapshotImageName }
          : {}
        : {};

      const countingLinesPartialObject = {};
      if (
        forceInitial ||
        (countingLinesToSet.length &&
          !this.state.analysis.countingLines.length &&
          !this.state.importedDatasetFromMeasurement)
      ) {
        countingLinesPartialObject.countingLines = countingLinesToSet;
      }

      const polygonsPartialObject = {};

      if (!isEqual(this.state.analysis.polygons, polygonsToSet) || forceInitial) {
        polygonsPartialObject.polygons = polygonsToSet;
      }

      // Update names of portlines whenever changed.
      // TODO: Robust checking, only update tempPolygons when the names have
      //  changed instead of updating at every call
      const tempPolygonsPartialObject = {};
      if (!recentlySaved && this.state.tempPolygons && !forceInitial) {
        tempPolygonsPartialObject.tempPolygons = this.state.tempPolygons.map(
          (tempPolygon, tempPolygonIndex) => {
            return {
              ...tempPolygon,
              name: polygonsToSet[tempPolygonIndex]?.name,
              port_lines: tempPolygon.port_lines.map(
                (portLine: PortLine, tempPolygonPortLineIndex) => {
                  return {
                    ...portLine,
                    name: polygonsToSet[tempPolygonIndex]?.port_lines[tempPolygonPortLineIndex]?.name,
                  };
                }
              ),
            };
          }
        );
      } else if (forceInitial) {
        tempPolygonsPartialObject.tempPolygons = [];
      }

      // Updates need to be intentional and strict to maintain expected behaviour
      this.setState({
        analysis: {
          ...this.state.analysis,
          ...countingLinesPartialObject,
          ...polygonsPartialObject,
          ...snapshotImageNamePartialObject,
        },
        ...tempPolygonsPartialObject,
        ...importedDatasetPartialObject,
      });
    },

    getMeasurementDataset: (countingLines, polygons) => {
      return {
        ...(countingLines
          ? {
              portLines: countingLines.map(portLine => {
                return {
                  ...this.state.mapPointsAnalysisToMeasurement(portLine),
                  ...this.state.getRemainingPortLineData(portLine),
                };
              }),
            }
          : {}),

        ...(polygons
          ? {
              polygons: polygons
                .filter((polygon: Polygon) => polygon.type !== 'vehicles')
                .map((polygon: Polygon) => {
                  return {
                    name: polygon.name,
                    type: polygon.type,
                    portLines: polygon.port_lines.map((portLine: PortLine) => {
                      return {
                        ...this.state.mapPointsAnalysisToMeasurement(portLine),
                        ...this.state.getRemainingPortLineData(portLine),
                      };
                    }),
                  };
                }),
            }
          : {}),
      };
    },
  };

  render() {
    return (
      <AnalysisContext.Provider value={this.state}>{this.props.children}</AnalysisContext.Provider>
    );
  }
}

export const AnalysisConsumer = AnalysisContext.Consumer;
