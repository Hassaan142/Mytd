//@flow
import React from 'react';
import { fabric } from 'fabric';
import { withStyles } from '@material-ui/core/styles';
import { AnalysisContext } from '../../context/Analysis';
import config from '../../analysisConfig';
import type { Line } from 'lib/polygonDrawing/typedefs';
import getCountingAreas from 'lib/polygonDrawing';
import type { ArgosAnalysisTrackObjects } from 'modules/measurements/typedefs';
import { VEHICLE_CLASSES_COLORS } from 'lib/constants';
import _ from 'lodash';

const styles = () => ({});
const MIN = 99;
const MAX = 999999;
const vehiclesPolygonType = config.vehiclesPolygonType;
const pedestriansPolygonType = config.pedestriansPolygonType;
const countingAreaPolygonType = config.countingAreaPolygonType;
const analysisTrackType = config.analysisTrackType;
const countingAreaEdgeLineColor = config.countingAreaEdgeLineColor;

type PolygonType =
  | 'vehicles'
  | 'pedestrians'
  | 'countingArea'
  | 'analysisTrack'
  | 'polygon'
  | 'text';

let polygonColors = {};
polygonColors[vehiclesPolygonType] = '#00589c';
polygonColors[pedestriansPolygonType] = '#84b819';
polygonColors[countingAreaPolygonType] = '#19b8a5';
polygonColors['overlapping'] = '#FF0000';

function polygonPositionHandler(dim, finalMatrix, fabricObject) {
  let x = fabricObject.points[this.pointIndex].x - fabricObject.pathOffset.x;
  let y = fabricObject.points[this.pointIndex].y - fabricObject.pathOffset.y;
  let defaultTransform = [x, y];
  return fabricObject.canvas
    ? fabricObject.canvas.viewportTransform
      ? fabric.util.transformPoint(
          { x: x, y: y },
          fabric.util.multiplyTransformMatrices(
            fabricObject.canvas.viewportTransform,
            fabricObject.calcTransformMatrix()
          )
        )
      : defaultTransform
    : defaultTransform;
}

// TODO: Remove implementation of analysis.polygons and map context.tempPolygons to measurementPolygons and measurement
//  portlines.
class NewPolygonDrawer extends React.Component {
  constructor(props) {
    super(props);
    this.countingLinesCanvasRef = React.createRef();
    this.analysisTracksCanvasRef = React.createRef();
    this.countingLinesCanvas = null;
    this.analysisTracksCanvas = null;
    this.activeLine = null;
    this.activeShape = false;
    this.pointArray = [];
    this.lineArray = [];
    this.shouldRefreshPolygon = false;
    this.shouldRefreshCanvasImg = false;
    this.shouldRefreshCanvasObj = false;
    this.shouldRefreshLineNames = false;
    this.shouldRefreshTracks = false;
    this.polygonMode = true;
    // first point of current drawing polygon.
    // used to close the polygon if same point clicked twice.
    this.initialPoint = null;
    // it contains fabric circles for current drawing polygon
    this.currentDrawingPolygonCircles = [];
    this.currentDrawingPolygonLines = [];
    this.state = { countingLines: [] };
  }

  componentDidMount() {
    this.initCountingLinesCanvas();
    this.initAnalysisTracksCanvas();
    this.refreshAll();
  }

  componentDidUpdate(prevProps) {
    if (prevProps.width !== this.props.width) {
      this.shouldRefreshCanvasObj = true;
      this.shouldRefreshCanvasImg = true;
      this.shouldRefreshPolygon = true;
      this.shouldRefreshLineNames = true;
      this.shouldRefreshTracks = true;
    }

    if (
      JSON.stringify(prevProps.polygons) !== JSON.stringify(this.props.polygons) ||
      this.context.getForcePolygonRender()
    ) {
      this.shouldRefreshPolygon = true;
      this.shouldRefreshLineNames = true;
    }

    let difference = this.props.points.filter((x) => !prevProps.points.includes(x));
    if (difference.length > 0 || prevProps.points.length !== this.props.points.length) {
      this.shouldRefreshPolygon = true;
      this.shouldRefreshLineNames = true;
    }

    if (this.canEnableDrawing()) {
      this.enableDrawing();
    } else {
      this.disableDrawing();
    }

    if (
      this.props.showTracks !== prevProps.showTracks ||
      !_.isEqual(this.props.analysisTracks, prevProps.analysisTracks)
    )
      this.shouldRefreshTracks = true;

    this.refreshAll();
  }

  initCountingLinesCanvas = () => {
    if (!this.countingLinesCanvasRef.current) return;
    const canvasObj = new fabric.Canvas(this.countingLinesCanvasRef.current);
    if (!canvasObj) return;
    canvasObj.on('mouse:down', this.onMouseDown);
    canvasObj.on('mouse:move', this.onMouseMove);
    canvasObj.on('mouse:up', this.onMouseUp);
    canvasObj.on('selection:created', this.onSelectCanvasObject);
    canvasObj.on('object:moved', this.onObjectMoved);
    canvasObj.on('object:modified', this.onObjectMoved);

    this.countingLinesCanvas = canvasObj;
    this.shouldRefreshCanvasObj = true;
    this.shouldRefreshCanvasImg = true;
    this.shouldRefreshPolygon = true;
    this.shouldRefreshLineNames = true;
    this.setState({ countingLines: this.props.points });
    if (this.props.points.length > 0) {
      this.disableDrawing();
    }
  };

  initAnalysisTracksCanvas = () => {
    if (!this.analysisTracksCanvasRef.current) return;
    const canvasObj = new fabric.Canvas(this.analysisTracksCanvasRef.current, {
      selection: false,
      interactive: false,
    });
    if (!canvasObj) return;
    this.analysisTracksCanvas = canvasObj;
    this.shouldRefreshTracks = true;
  };

  getCanvasObjects = (...polygonTypes: PolygonType) =>
    !polygonTypes?.length
      ? this.countingLinesCanvas.getObjects()
      : _.flatten(
          polygonTypes.map((polygonType) =>
            (polygonType === 'analysisTrack'
              ? this.analysisTracksCanvas
              : this.countingLinesCanvas
            ).getObjects(polygonType)
          )
        );

  canEnableDrawing = () => {
    return !!this.context.getSelectedPolygonType();
  };

  enableDrawing = () => {
    this.polygonMode = true;

    this.getCanvasObjects('polygon', 'text').forEach(function (canvasObj) {
      canvasObj.selectable = false;
    });
  };

  verifyForisIntersectingPolygons = (polygons) => {
    let interstingPolygons = [];
    let hasOverlappingPolygons = false;
    for (let i = 0; i < polygons.length; i++) {
      // verify polygon intersection only for pedestrian polygons
      if (polygons[i].type === config.vehiclesPolygonType) {
        continue;
      }

      for (let j = 0; j < polygons.length; j++) {
        // skip self intersection
        if (i === j) {
          continue;
        }

        if (interstingPolygons[j] && interstingPolygons[j] === i) {
          // already know that these polygon has overlapping
          // see interstingPolygons[i] = j;
          // if polygonA intersects polygonB
          // then don't need to check if polygonB intersects polygonA
          continue;
        }

        // verify polygon intersection only for pedestrian polygons
        if (polygons[j].type === config.vehiclesPolygonType) {
          continue;
        }

        let canvasObj1 = polygons[i].canvasObject;
        let canvasObj2 = polygons[j].canvasObject;

        if (!canvasObj1 || !canvasObj2) {
          // todo@sb: add some error
          // console.warn('canvasObj1 or canvasObj2 does not exists');
          return false;
        }

        if (this.isIntersecting(canvasObj1, canvasObj2)) {
          hasOverlappingPolygons = true;
          interstingPolygons[i] = j;
          canvasObj1.fill = polygonColors['overlapping'];
          canvasObj2.fill = polygonColors['overlapping'];
        }
      }
    }
    if (this.context.getOverlappingPolygons() !== hasOverlappingPolygons) {
      this.context.setOverlappingPolygons(hasOverlappingPolygons);
    }
  };

  disableDrawing = () => {
    this.polygonMode = false;

    const polygons = this.getPolygons();

    if (!this.props.readOnly) {
      this.verifyForisIntersectingPolygons(polygons);
    }
  };

  refreshAll = () => {
    if (this.shouldRefreshCanvasObj) {
      this.refreshCanvasObj();
    }

    if (this.shouldRefreshCanvasImg) {
      this.refreshCanvasImg();
    }

    this.refreshPolygonCorners();

    if (this.shouldRefreshPolygon) {
      this.refreshPolygon();
    }

    if (this.shouldRefreshLineNames) {
      const polygons = this.getPolygons();
      this.drawLineNames(polygons);
    }

    if (this.props.showTracks) {
      if (this.shouldRefreshTracks) {
        this.drawAnalysisTracks();
      }
    } else {
      this.analysisTracksCanvas.clear();
    }
  };

  getPolygons = () => {
    return this.props.polygons || [];
  };

  refreshPolygonCorners = () => {
    const imgWidth = this.props.width;
    const imgHeight = this.props.height;
    if (imgWidth === 0 || imgHeight === 0) {
      // ???
      // noinspection UnnecessaryReturnStatementJS
      return;
    }
  };

  refreshPolygon = () => {
    // TODO:Hassan: We can remove this binding if we convert the foreach functions to an arrow function (probably)
    let self = this;
    this.getCanvasObjects('polygon', countingAreaPolygonType).forEach(function (canvasObj) {
      self.countingLinesCanvas.remove(canvasObj);
    });

    let selectable = !this.props.readOnly;

    const polygons = this.getPolygons();
    polygons.forEach(function (polygon) {
      const hasControls = true;
      const evented = true;
      const canvasObj = self.createPolygon(polygon, selectable, hasControls, evented);
      canvasObj.hasBorders = false;
      polygon['canvasObject'] = canvasObj;
      let canvas = self.countingLinesCanvas;
      canvas.add(canvasObj);
      if (canvasObj.selectable) {
        if (canvasObj.points && canvasObj.points.length > 0) {
          let lastControl = canvasObj.points.length - 1;
          canvasObj.controls = canvasObj.points.reduce(function (acc, point, index) {
            acc['p' + index] = new fabric.Control({
              positionHandler: polygonPositionHandler,
              actionHandler: self.anchorWrapper(
                index > 0 ? index - 1 : lastControl,
                self.actionHandler
              ),
              actionName: 'modifyPolygon',
              pointIndex: index,
            });

            return acc;
          }, {});
        }
        canvasObj.cornerStyle = 'circle';
        canvasObj.cornerColor = 'rgba(255,0,0,0.5)';

        if (!canvas.getActiveObject()) {
          canvas.setActiveObject(canvasObj);
        }
      }
    });

    // Draw counting areas for vehicle polygons
    polygons
      .filter((polygon) => polygon.type === vehiclesPolygonType)
      .forEach((polygon) => {
        const countingAreas = getCountingAreas(
          polygon.port_lines,
          this.props.width,
          this.props.height
        );
        countingAreas.areas.forEach((area) =>
          this.countingLinesCanvas.add(
            new fabric.Polygon(area.points, {
              strokeWidth: 4,
              stroke: countingAreaEdgeLineColor,
              opacity: 0.4,
              type: countingAreaPolygonType,
              fill: null,
              hasBorders: true,
              objectCaching: false,
              transparentCorners: false,
              selectable: false,
              hasControls: false,
              evented: false,
            })
          )
        );
      });

    this.context.setTempPolygons(polygons);

    this.shouldRefreshPolygon = false;
    this.countingLinesCanvas.requestRenderAll();
    this.context.setForcePolygonRender(false);
  };

  refreshCanvasImg = () => {
    if (!this.props.imgUrl) {
      return;
    }

    const canvas = this.countingLinesCanvas;
    canvas.renderAll();
    this.shouldRefreshCanvasImg = false;
  };

  refreshCanvasObj = () => {
    this.countingLinesCanvas.setWidth(this.props.width);
    this.countingLinesCanvas.setHeight(this.props.height);
    this.analysisTracksCanvas.setWidth(this.props.width);
    this.analysisTracksCanvas.setHeight(this.props.height);
    this.shouldRefreshCanvasObj = false;
  };

  createCircle = (point_x, point_y, fill) => {
    let random = Math.floor(Math.random() * (MAX - MIN + 1)) + MIN;
    let id = new Date().getTime() + random;

    return new fabric.Circle({
      radius: 10,
      fill: fill ? fill : '#ffffff',
      opacity: 0.5,
      left: point_x,
      top: point_y,
      selectable: false,
      hasBorders: false,
      hasControls: false,
      originX: 'center',
      originY: 'center',
      type: 'circle',
      evented: true,
      id: id,
    });
  };

  createLine = (linePoints) => {
    return new fabric.Line(linePoints, {
      strokeWidth: 2,
      fill: '#999999',
      stroke: '#999999',
      class: ' line',
      originX: 'center',
      originY: 'center',
      selectable: false,
      hasBorders: false,
      hasControls: false,
      type: 'line',
      evented: false,
    });
  };

  getPolygonColor(polygonType) {
    return polygonColors[polygonType];
  }

  createPolygon = (polygon, selectable, hasControls, evented) => {
    const { width, height } = this.props;
    const polygonPoints = [];
    polygon.points.forEach(function (point) {
      if (point.hasOwnProperty('rx') && point.hasOwnProperty('ry')) {
        if (point.rx * width !== point.x || point.ry * width !== point.y) {
          let newPolygonPoint = {
            rx: point.rx,
            ry: point.ry,
            x: point.rx * width,
            y: point.ry * height,
          };
          polygonPoints.push(newPolygonPoint);
        } else {
          polygonPoints.push(point);
        }
      } else {
        polygonPoints.push(point);
      }
    });

    return new fabric.Polygon(polygonPoints, {
      strokeWidth: 0,
      opacity: 0.4,
      objectCaching: false,
      transparentCorners: false,
      selectable: selectable,
      hasBorders: false,
      hasControls: hasControls,
      type: 'polygon',
      fill: this.getPolygonColor(polygon.type),
      evented: evented,
    });
  };

  actionHandler = (eventData, transform, x, y) => {
    this.removeLineNames();
    let polygon = transform.target,
      currentControl = polygon.controls[polygon.__corner],
      mouseLocalPosition = polygon.toLocalPoint(new fabric.Point(x, y), 'center', 'center'),
      polygonBaseSize = polygon._getNonTransformedDimensions(),
      size = polygon._getTransformedDimensions(0, 0);
    polygon.points[currentControl.pointIndex] = {
      x: (mouseLocalPosition.x * polygonBaseSize.x) / size.x + polygon.pathOffset.x,
      y: (mouseLocalPosition.y * polygonBaseSize.y) / size.y + polygon.pathOffset.y,
    };
    let points = [];
    polygon.points.forEach(function (point) {
      points.push({
        left: point.x,
        top: point.y,
      });
    });
    this.setState({ countingLines: this.preProcessPointsToLines(points) });

    return true;
  };

  anchorWrapper = (anchorIndex, fn) => {
    return function (eventData, transform, x, y) {
      let fabricObject = transform.target,
        absolutePoint = fabric.util.transformPoint(
          {
            x: fabricObject.points[anchorIndex].x - fabricObject.pathOffset.x,
            y: fabricObject.points[anchorIndex].y - fabricObject.pathOffset.y,
          },
          fabricObject.calcTransformMatrix()
        ),
        actionPerformed = fn(eventData, transform, x, y),
        polygonBaseSize = fabricObject._getNonTransformedDimensions(),
        newX = (fabricObject.points[anchorIndex].x - fabricObject.pathOffset.x) / polygonBaseSize.x,
        newY = (fabricObject.points[anchorIndex].y - fabricObject.pathOffset.y) / polygonBaseSize.y;
      fabricObject.setPositionByOrigin(absolutePoint, newX + 0.5, newY + 0.5);

      return actionPerformed;
    };
  };

  addPoint = (options) => {
    const canvas = this.countingLinesCanvas;

    let point_x = options.absolutePointer.x;
    let point_y = options.absolutePointer.y;
    let circle = this.createCircle(point_x, point_y);

    let points = [point_x, point_y, point_x, point_y];
    let line = this.createLine(points);

    let polygon;
    if (this.activeShape) {
      let pos = canvas.getPointer(options.e);
      let points = this.activeShape.get('points');
      points.push({ x: pos.x, y: pos.y });
      polygon = this.createPolygon(
        {
          points: points,
          type: this.context.getSelectedPolygonType(),
        },
        false,
        false,
        false
      );
      canvas.remove(this.activeShape);
    } else {
      let polyPoint = [{ x: point_x, y: point_y }];
      polygon = this.createPolygon(
        {
          points: polyPoint,
          type: this.context.getSelectedPolygonType(),
        },
        false,
        false,
        false
      );
    }
    canvas.add(polygon);
    this.activeShape = polygon;
    this.activeLine = line;
    this.pointArray.push(circle);
    this.currentDrawingPolygonCircles.push(circle);

    if (this.initialPoint === null) {
      this.initialPoint = circle;
    }
    this.lineArray.push(line);
    this.currentDrawingPolygonLines.push(line);
    canvas.add(line);
    canvas.add(circle);
    canvas.selection = false;
    canvas.renderAll();
  };

  createCountingLine = (lineName, p1, p2): Line => {
    const canvas = this.countingLinesCanvas;
    const imgWidth = canvas.width;
    const imgHeight = canvas.height;
    return {
      name: lineName,
      x: p1.left,
      rx: p1.left / imgWidth,
      y: p1.top,
      ry: p1.top / imgHeight,
      x1: p2.left,
      rx1: p2.left / imgWidth,
      y1: p2.top,
      ry1: p2.top / imgHeight,
      description: '',
      disabled: false,
      distance: 0,
    };
  };

  preProcessPointsToLines = (points, prefix): Line[] => {
    let self = this;
    let result = [];

    // todo@sb: replace foreach with for and iterate
    // from index=1 to points.length + 1
    //  connect current point with previous one to make line
    points.forEach(function (point, index) {
      if (index === 0) {
        return;
      }

      let previousPoint = points[index - 1];
      let lineName = String.fromCharCode(65 + index - 1);
      if (prefix) {
        lineName = prefix + lineName;
      }
      result.push(self.createCountingLine(lineName, previousPoint, point));
    });

    // todo@sb: when replace foreach with for and use correct indexes,
    // then next lines won't be needed
    let lineName = String.fromCharCode(65 + points.length - 1);
    if (prefix) {
      lineName = prefix + lineName;
    }
    result.push(this.createCountingLine(lineName, points[points.length - 1], points[0]));

    return result;
  };

  removeLineNames = () => {
    const canvas = this.countingLinesCanvas;

    this.getCanvasObjects('text').forEach(function (canvasObj) {
      canvas.remove(canvasObj);
    });
  };

  drawPolygonName = (polygon) => {
    if (polygon.points.length < 2) {
      return;
    }
    const canvas = this.countingLinesCanvas;

    const point1 = polygon.points[0];
    const point2 = polygon.points[1];

    if (!point1.hasOwnProperty('x') || !point1.hasOwnProperty('y')) {
      point1.x = point1.rx / canvas.width;
      point1.y = point1.ry / canvas.height;
    }

    if (!point2.hasOwnProperty('x') || !point2.hasOwnProperty('y')) {
      point2.x = point2.rx / canvas.width;
      point2.y = point2.ry / canvas.height;
    }

    const x = point1.x;
    const y = point1.y;
    const x1 = point2.x;
    const y1 = point2.y;
    let left = x + (x1 - x) / 2;
    let top = y + (y1 - y) / 2;
    if (polygon.hasOwnProperty('canvasObject') && polygon.canvasObject) {
      const centerPoint = polygon.canvasObject.getCenterPoint();
      left = centerPoint.x;
      top = centerPoint.y;
    }

    canvas.add(
      new fabric.Text(polygon?.name, {
        type: 'text',
        selectable: false,
        fontFamily: 'bold 36px sans',
        fill: 'red',
        left: left,
        top: top,
      })
    );
  };

  drawLineNames = (polygons) => {
    // todo@sb: auto selected type of polygon
    // todo@sb: check line names for pedestrians polygons
    const self = this;
    const canvas = this.countingLinesCanvas;
    const imgWidth = canvas.width;
    const imgHeight = canvas.height;
    this.removeLineNames();

    polygons.forEach(function (polygon, index) {
      if (polygon.type === config.vehiclesPolygonType) {
        polygon.port_lines.forEach(function (line) {
          let x = line.rx * imgWidth;
          let y = line.ry * imgHeight;
          let x1 = line.rx1 * imgWidth;
          let y1 = line.ry1 * imgHeight;

          let lineName = line.name;
          if (lineName === undefined) {
            lineName = '';
          }

          canvas.add(
            new fabric.Text(lineName, {
              type: 'text',
              selectable: false,
              fontFamily: 'bold 36px sans',
              fill: 'red',
              left: x + (x1 - x) / 2,
              top: y + (y1 - y) / 2,
            })
          );
        });
      } else {
        if(polygon.name === undefined){
          polygon.name = 'P' + index;
        }
        self.drawPolygonName(polygon);
      }
    });
    canvas.requestRenderAll();
    this.shouldRefreshLineNames = false;
  };

  getRelativePoint = (point) => {
    if (!point) {
      return false;
    }

    if (!point.hasOwnProperty('top') || !point.hasOwnProperty('left')) {
      return false;
    }

    const imgWidth = this.props.width;
    const imgHeight = this.props.height;

    return { rx: point.left / imgWidth, ry: point.top / imgHeight };
  };

  preProcessNegativePoint = (point) => {
    if (point.x < 0) {
      point.x = 0;
    }

    if (point.y < 0) {
      point.y = 0;
    }

    return point;
  };

  extractPointsFromPolygon = (canvasObj) => {
    let newPoints = [];
    for (let item in canvasObj.oCoords) {
      if (canvasObj.oCoords.hasOwnProperty.call(canvasObj.oCoords, item)) {
        let point = canvasObj.oCoords[item];
        point = this.preProcessNegativePoint(point);
        let relativePoint = this.getRelativePoint({
          top: point.y,
          left: point.x,
        });
        newPoints.push({
          x: point.x,
          y: point.y,
          rx: relativePoint.rx,
          ry: relativePoint.ry,
        });
      }
    }

    return newPoints;
  };

  generatePolygon = (pointArray, lineArray, polygonType) => {
    const self = this;
    const canvas = this.countingLinesCanvas;
    let points = [];
    pointArray.forEach(function (point) {
      const relativePoint = self.getRelativePoint(point);
      points.push({
        x: point.left,
        y: point.top,
        rx: relativePoint.rx,
        ry: relativePoint.ry,
      });
      canvas.remove(point);
    });
    lineArray.forEach(function (line) {
      canvas.remove(line);
    });
    this.countingLinesCanvas.remove(this.activeShape).remove(this.activeLine);
    this.countingLinesCanvas.selection = false;

    const polygonName = this.generatePolygonName(polygonType);
    const lines: Line[] = this.preProcessPointsToLines(
      this.currentDrawingPolygonCircles,
      polygonName
    );
    let polygons = this.getPolygons();

    this.context.setTempPolygons([
      ...polygons,
      {
        name: polygonName,
        type: polygonType,
        points: points,
        description: '',
        canvasObject: this.activeShape,
        port_lines: lines,
      },
    ]);

    this.setState({
      countingLines: lines,
    });

    this.activeLine = null;
    this.activeShape = null;

    this.disableDrawing();
    this.clearDrawingPolygonVariables();
    return lines;
  };

  generatePolygonName = (polygonType) => {
    if (polygonType === config.vehiclesPolygonType) {
      return '';
    }

    const numPedestriansPolygons = this.getPolygons().filter(
      (polygon) => polygon.type === config.pedestriansPolygonType
    ).length;

    return 'P' + (numPedestriansPolygons + 1);
  };

  clearDrawingPolygonVariables = () => {
    // this.pointArray = [];
    this.initialPoint = null;
    this.currentDrawingPolygonCircles = [];
    this.currentDrawingPolygonLines = [];
    this.context.setSelectedPolygonType(null);
  };

  onMouseDown = (e) => {
    if (this.props.readOnly) {
      return;
    }

    if (!this.polygonMode) {
      return;
    }

    if (e.target && this.polygonMode) {
      this.countingLinesCanvas.discardActiveObject();
    }

    const isWithinTolerance = (x1, y1, x2, y2, tolerance = 20) => {
      return Math.abs(x1 - x2) <= tolerance && Math.abs(y1 - y2) <= tolerance;
    };

    if (
      e.pointer && this.initialPoint &&
      isWithinTolerance(e.pointer.x, e.pointer.y, this.initialPoint.left, this.initialPoint.top)
    ) {
      const lines = this.generatePolygon(
        this.currentDrawingPolygonCircles,
        this.currentDrawingPolygonLines,
        this.context.getSelectedPolygonType()
      );
      return;
    }

    if (this.polygonMode && this.assertPointDoesntExist(e)) {
      this.addPoint(e);
    }
  };

  assertPointDoesntExist = (e) => {
    if (!this.activeShape) {
      return true;
    }

    const points = this.activeShape.get('points');
    const pointX = Math.ceil(e.absolutePointer.x);
    const pointY = Math.ceil(e.absolutePointer.y);

    // iterate all points and check if given one is already added
    // last item in points is the same point. So it shouldn't be checked.
    for (let i = 0; i < points.length - 1; i++) {
      const point = points[i];

      if (Math.ceil(point.x) === pointX && Math.ceil(point.y) === pointY) {
        return false;
      }
    }

    return true;
  };

  assertPointNotInPolygon = (point, vs) => {
    // ray-casting algorithm based on
    // https://wrf.ecse.rpi.edu/Research/Short_Notes/pnpoly.html/pnpoly.html

    let x = point[0],
      y = point[1];

    let inside = false;
    for (let i = 0, j = vs.length - 1; i < vs.length; j = i++) {
      let xi = vs[i][0],
        yi = vs[i][1];
      let xj = vs[j][0],
        yj = vs[j][1];

      let intersect = yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi;
      if (intersect) inside = !inside;
    }

    return inside;
  };

  isIntersecting = (obj1, obj2) => {
    if (!obj1 || !obj2) {
      return false;
    }

    if (!obj1.hasOwnProperty('points') || !obj2.hasOwnProperty('points')) {
      return false;
    }

    if (!obj1.hasOwnProperty('oCoords') || !obj2.hasOwnProperty('oCoords')) {
      return false;
    }

    let result = new fabric.Intersection();
    let points1 = obj1.points,
      points2 = obj2.points,
      length1 = points1.length,
      length2 = points2.length,
      a1,
      a2,
      b1,
      b2;

    // Check if one object lies within the other.
    if (
      obj1.isContainedWithinObject(obj2, false, true) ||
      obj2.isContainedWithinObject(obj1, false, true)
    )
      return true;

    // Check for intersection between all edges.
    for (let i = 0; i < length1; i++) {
      a1 = points1[i];
      a2 = points1[(i + 1) % length1];

      for (let j = 0; j < length2; j++) {
        b1 = points2[j];
        b2 = points2[(j + 1) % length2];
        result = fabric.Intersection.intersectLineLine(a1, a2, b1, b2);

        if (result.status === 'Intersection') {
          // It's not an intersection if we have only 1 intersection point and if this one is the end of one of our lines.
          let allPoints = [a1, a2, b1, b2];
          if (result.points.length > 1) {
            return true;
          } else if (!this.assertPointNotInPolygon(result.points[0], allPoints)) {
            return true;
          } else if (
            obj2.containsPoint(a1) ||
            obj2.containsPoint(a2) ||
            obj1.containsPoint(b1) ||
            obj1.containsPoint(b2)
          ) {
            // But it is if one corner of an edge is within the other object.
            return true;
          }
        }
      }
    }

    return false;
  };

  onMouseMove = (e) => {
    if (this.props.readOnly) {
      return;
    }

    // if (this.state.polygons.length > 0) {
    //   return;
    // }

    let point_x = e.absolutePointer.x;
    let point_y = e.absolutePointer.y;

    if (this.activeLine && this.activeLine.class.includes('line')) {
      this.activeLine.set({ x2: point_x, y2: point_y });
      let points = this.activeShape.get('points');
      points[this.currentDrawingPolygonCircles.length] = {
        // points[this.pointArray.length] = {
        x: point_x,
        y: point_y,
      };

      this.activeShape.set({
        points: points,
      });
      this.countingLinesCanvas.renderAll();
    }

    this.countingLinesCanvas.renderAll();
  };

  onMouseUp = (e) => {
    if (this.props.readOnly) {
      return;
    }
    if (this.polygonMode) {
      return;
    }

    this.props.setCountingLines(this.state.countingLines);
  };

  onObjectMoved = (e) => {
    let polygons = this.getPolygons();
    const self = this;

    polygons.forEach(function (polygon) {
      if (polygon.canvasObject === e.target) {
        const newPoints = self.extractPointsFromPolygon(e.target);
        polygon.points = newPoints;

        const newLines = self.preProcessPointsToLines(
          newPoints.map(function (point) {
            return { left: point.x, top: point.y };
          })
        );

        // TODO: -Hassan: Very messy quickfix, need to keep an eye on this
        const mergedLines = newLines.map((newLine, index) => {
          const { rx, rx1, ry, ry1, x, x1, y, y1, ...portLineInfo } = polygon.port_lines[index];
          return {
            ...newLine,
            ...portLineInfo,
          };
        });

        polygon.port_lines = mergedLines;
        self.props.setCountingLines(mergedLines);
        self.setState({ countingLines: mergedLines });
        self.context.setTempPolygons(polygons);
        self.shouldRefreshPolygon = true;
        self.shouldRefreshLineNames = true;
      }
    });
  };

  onSelectCanvasObject = (e) => {
    if (this.getPolygons().length > 0 && e.selected && e.selected.length > 0) {
      this.context.setSelectedPolygonType(null);
    }
  };

  drawAnalysisTracks = () => {
    this.analysisTracksCanvas.clear();
    const analysisTracks: ArgosAnalysisTrackObjects = this.props.analysisTracks;

    if (!analysisTracks.length) return;
    analysisTracks.forEach((track) => {
      const absoluteCoordinatePoints = track.trackData.points.map((point) => ({
        x: point.positionX,
        y: point.positionY,
      }));
      const relativeCoordinatesPoints = absoluteCoordinatePoints.map(({ x, y }) => ({
        x: x * this.props.width,
        y: y * this.props.height,
      }));

      this.analysisTracksCanvas.add(
        new fabric.Polyline(relativeCoordinatesPoints, {
          selectable: false,
          stroke: VEHICLE_CLASSES_COLORS[track.vehicleClass],
          strokeWidth: 1,
          originX: 'center',
          originY: 'center',
          evented: false,
          fill: null,
          opacity: 0.3,
          type: analysisTrackType,
        })
      );
    });
    this.shouldRefreshTracks = false;
  };

  render() {
    const { width, height } = this.props;

    return (
      <div style={{ position: 'relative', zIndex: 0 }}>
        <div style={{ position: 'absolute', zIndex: 200 }}>
          <canvas id="c" ref={this.countingLinesCanvasRef} width={width} height={height} />
        </div>
        <div style={{ position: 'absolute', zIndex: 100 }}>
          <canvas id="c2" ref={this.analysisTracksCanvasRef} width={width} height={height} />
        </div>
      </div>
    );
  }
}

NewPolygonDrawer.contextType = AnalysisContext;
const StyledPolygonDrawer = withStyles(styles)(NewPolygonDrawer);

export { StyledPolygonDrawer as NewPolygonDrawer };
