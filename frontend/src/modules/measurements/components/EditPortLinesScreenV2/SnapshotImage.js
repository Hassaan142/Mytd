//@flow
import React from 'react';
import PropTypes from 'prop-types';
import DeleteIcon from '@material-ui/icons/Delete';
import StopIcon from '@material-ui/icons/Stop';
import { withStyles } from '@material-ui/core/styles';
import { ResizableIconButton } from './ResizableIconButton';
import CircularProgress from '@material-ui/core/CircularProgress';
import { DynamicSizeSnapshotHOC } from './DynamicSizeSnapshotHOC';
import CountingLinesIcon from './icons/CountingLinesIcon';
import { AnalysisContext } from '../../context/Analysis';
import DistanceMeasurementIcon from './icons/DistanceMeasurementIcon';
import analysisTypes from '../../analysisTypes';
import { NewPolygonDrawer } from './NewPolygonDrawer';
import Typography from '@material-ui/core/Typography';
import { T } from 'lib/lioness';
import analysisConfig from '../../analysisConfig';

const styles = (theme) => ({
  overlay: {
    alignItems: 'center',
    position: 'absolute',
    top: 0,
    bottom: 0,
    left: 0,
    right: 0,
    cursor: 'pointer',
  },
  stopCapture: {
    position: 'absolute',
    top: 0,
    bottom: 0,
    left: 0,
    right: 0,
  },
  container: {
    position: 'relative',
    margin: 'auto',
  },
  stopIcon: {
    color: theme.palette.primary.dark,
    fontSize: 60,
    position: 'absolute',
    top: '50%',
    left: '50%',
    transform: 'translate(-50%, -50%)',
  },
  actionIcons: {
    color: theme.palette.primary.dark,
    position: 'absolute',
    top: '50%',
    left: '50%',
    transform: 'translate(-50%, -50%)',
  },
  icon: {
    color: theme.palette.primary.dark,
    fontSize: 60,
    zIndex: 1000,
  },
  capturingIconsContainer: {
    display: 'grid',
  },
  stopIconContainer: {
    color: theme.palette.primary.dark,
    gridColumn: 1,
    gridRow: 1,
  },
  progressContainer: {
    color: theme.palette.primary.dark,
    padding: 12,
    gridColumn: 1,
    gridRow: 1,
  },
  circularProgress: {
    color: theme.palette.primary.dark,
  },
  button: {
    padding: 3,
  },
  overlappingErrorContainer: {
    width: '100%',
    zIndex: 99,
    position: 'absolute',
    display: 'flex',
    flexDirection: 'row',
    justifyContent: 'center',
    backgroundColor: '#FFFFFF',
  },
  overlappingPolygonsError: {
    color: '#ff0000',
  },
  header: {
    position: 'absolute',
    backgroundColor: 'rgba(245, 5, 5, 0.19)',
    left: 0,
    right: 0,
  },
  footer: {
    position: 'absolute',
    backgroundColor: 'rgba(245, 5, 5, 0.19)',
    left: 0,
    right: 0,
    bottom: 0,
  },
  left: {
    position: 'absolute',
    backgroundColor: 'rgba(245, 5, 5, 0.19)',
    left: 0,
    right: 0,
    height: '100%',
  },
  right: {
    position: 'absolute',
    backgroundColor: 'rgba(245, 5, 5, 0.19)',
    top: 0,
    right: 0,
    height: '100%',
  },
});

class SnapshotImage extends React.Component {
  constructor(props) {
    super(props);

    this.countingLinesCanvasRef = React.createRef();
  }

  componentDidMount() {
    if (this.props.readOnly === true) {
      this.context.setTempPolygons([]);
    }

    this.renderLines();
  }

  componentDidUpdate() {
    this.renderLines();
  }

  drawLine(ctx, x, y, stopX, stopY, colour) {
    ctx.strokeStyle = colour;
    ctx.lineWidth = 5;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(stopX, stopY);
    ctx.closePath();
    ctx.stroke();
  }

  renderLines() {
    const { countingLines, snapshotImage } = this.props;

    let linesCount = 0;
    let linesColour = '#ff0000';
    if (this.props.analysis.type) {
      linesCount = analysisTypes[this.props.analysis.type].linesCount;
      linesColour = analysisTypes[this.props.analysis.type].linesColour;
    }

    if (!snapshotImage) {
      return;
    }

    const canvas = this.countingLinesCanvasRef.current;
    if (!canvas) {
      return;
    }

    const ctx = canvas.getContext('2d');

    ctx.font = 'bold 36px sans';
    ctx.lineWidth = 1;
    if (!this.countingLinesCanvasRef.current) {
      return;
    }

    const canvasWidth = this.props.width;
    const canvasHeight = this.props.height;
    ctx.clearRect(0, 0, canvasWidth, canvasHeight);
    countingLines.map((line, i) => {
      if (i >= linesCount) {
        return false;
      }

      const x = line.rx * canvasWidth;
      const y = line.ry * canvasHeight;
      const x1 = line.rx1 * canvasWidth;
      const y1 = line.ry1 * canvasHeight;

      this.drawLine(ctx, x, y, x1, y1, linesColour);
      ctx.fillText(line.name, x + (x1 - x) / 2, y + (y1 - y) / 2);

      return true;
    });
  }

  renderOverlayIcons() {
    if (this.props.hasActionButtons && this.props.snapshotImage) {
      const { classes } = this.props;
      if (this.props.isCapturing) {
        return (
          <div className={classes.overlay}>
            <div className={classes.actionIcons}>
              <div className={classes.capturingIconsContainer}>
                <div className={classes.stopIconContainer}>
                  <ResizableIconButton size="extra_large" onClick={this.props.stopCapturing}>
                    <StopIcon className={classes.icon} />
                  </ResizableIconButton>
                </div>
                <div className={classes.progressContainer}>
                  <CircularProgress size={64} className={classes.circularProgress} />
                </div>
              </div>
            </div>
          </div>
        );
      }

      return (
        <div className={classes.overlay}>
          <div className={classes.actionIcons}>
            <ResizableIconButton
              className={classes.button}
              size="extra_large"
              color="primary"
              onClick={this.props.clearSnapshotImage}
            >
              <DeleteIcon className={classes.icon} />
            </ResizableIconButton>
            {this.props.analysis.type === analysisTypes.traffic.name && (
              <ResizableIconButton
                className={classes.button}
                size="extra_large"
                color="primary"
                onClick={this.props.editCountingLines}
              >
                <CountingLinesIcon />
              </ResizableIconButton>
            )}
            {this.props.analysis.type === analysisTypes.speed.name && (
              <ResizableIconButton
                className={classes.button}
                size="extra_large"
                color="primary"
                onClick={this.props.editCountingLines}
              >
                <DistanceMeasurementIcon />
              </ResizableIconButton>
            )}
          </div>
        </div>
      );
    }

    return null;
  }

  getCanvas() {
    const { width, height, snapshotImage } = this.props;
    if (this.props.analysis.type === 'traffic') {
      let readOnly = false;
      if (this.props.readOnly) {
        readOnly = this.props.readOnly;
      }

      // it seems this is an old measurement with only 1 polygon for vehicles
      if (this.props.analysis.id && !this.props.analysis.polygons) {
        return (
          <></>
          // <PolygonDrawerLegacy
          //   readOnly={readOnly}
          //   setCountingLines={this.props.setCountingLines}
          //   points={this.props.countingLines}
          //   width={width}
          //   height={height}
          //   imgUrl={snapshotImage}
          // />
        );
      }

      return (
        <NewPolygonDrawer
          readOnly={readOnly}
          analysis={this.props.analysis}
          polygons={this.getPolygons()}
          setCountingLines={this.props.setCountingLines}
          points={this.props.countingLines}
          width={width}
          height={height}
          imgUrl={snapshotImage}
        />
      );
    }

    return (
      <canvas
        style={{ touchAction: 'none' }}
        width={width}
        height={height}
        onTouchStart={this.props.onTouchStart}
        onTouchEnd={this.onTouchEnd}
        onTouchMove={this.props.onTouchMove}
        onMouseDown={this.props.onMouseDown}
        onMouseMove={this.props.onMouseMove}
        onMouseUp={this.props.onMouseUp}
        ref={this.countingLinesCanvasRef}
      />
    );
  }

  getPolygons = () => {
    const tempPolygons = this.context.tempPolygons;
    if (tempPolygons.length > 0) {
      return tempPolygons;
    }

    // prevent referencing to the original array
    return JSON.parse(JSON.stringify(this.props.analysis.polygons));
  };

  render() {
    const { classes, width, height, snapshotImage } = this.props;
    const canvas = this.getCanvas();

    this.renderLines();

    return (
      <div
        className={classes.container}
        style={{
          width,
          height,
          backgroundImage: 'url(' + snapshotImage + ')',
          backgroundSize: '100% 100%',
        }}
      >
        {this.context.getOverlappingPolygons() && (
          <div className={classes.overlappingErrorContainer}>
            <Typography className={classes.overlappingPolygonsError}>
              <T>Pedestrian polygons shall not overlap each other.</T>
            </Typography>
          </div>
        )}
        {!this.props.editCountingLines && analysisConfig.dangerArea && (
          <div>
            <div
              className={classes.header}
              style={{ height: analysisConfig.dangerArea.top + '%' }}
            ></div>
            <div
              className={classes.left}
              style={{ width: analysisConfig.dangerArea.left + '%' }}
            ></div>
            <div
              className={classes.right}
              style={{ width: analysisConfig.dangerArea.right + '%' }}
            ></div>
            <div
              className={classes.footer}
              style={{ height: analysisConfig.dangerArea.bottom + '%' }}
            ></div>
          </div>
        )}
        {canvas}
        {this.renderOverlayIcons()}
      </div>
    );
  }
}

SnapshotImage.propTypes = {
  width: PropTypes.number,
  height: PropTypes.number,
  snapshotImage: PropTypes.string,
  onTouchStart: PropTypes.func,
  onTouchMove: PropTypes.func,
  onTouchEnd: PropTypes.func,
  onMouseUp: PropTypes.func,
  setCountingLines: PropTypes.func,
  onMouseMove: PropTypes.func,
  onMouseDown: PropTypes.func,
  clearSnapshotImage: PropTypes.func,
  editCountingLines: PropTypes.func,
  hasActionButtons: PropTypes.bool,
  countingLines: PropTypes.array,
};

SnapshotImage.contextType = AnalysisContext;
const SnapshotImageWithStyles = withStyles(styles)(SnapshotImage);
const DynamicSizeSnapshotImage = DynamicSizeSnapshotHOC(SnapshotImageWithStyles);

export { SnapshotImageWithStyles as SnapshotImage, DynamicSizeSnapshotImage };
