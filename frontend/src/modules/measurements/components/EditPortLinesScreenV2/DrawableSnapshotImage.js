//@flow
import React from 'react';
import { DynamicSizeSnapshotHOC } from './DynamicSizeSnapshotHOC';
import analysisTypes from '../../analysisTypes';
import { SnapshotImage } from './SnapshotImage';

class DrawableSnapshotImage extends React.Component {
  constructor(props) {
    super(props);

    this.state = {
      countingLines: null,
      drawnLines: null,
      temporaryLine: {},
      isDrawing: false,
      enableDrawing: true,
      lastX: 0,
      lastY: 0,
    };
  }

  getCountingLines = () => {
    return this.state.countingLines || this.props.countingLines;
  };

  addLine(startX, startY, x, y) {
    const { width, height, countingLines } = this.props;

    let addLinesName = false;
    if (this.props.analysis.type) {
      addLinesName = analysisTypes[this.props.analysis.type].addLineNames;
    }

    const relX = x / width;
    const relY = y / height;
    const relStartX = startX / width;
    const relStartY = startY / height;

    const oldDrawnLines = this.state.drawnLines || countingLines;

    let lineName = '';
    if (addLinesName) {
      lineName = String.fromCharCode(65 + oldDrawnLines.length);
    }

    const lines = [
      ...oldDrawnLines,
      {
        rx: relStartX,
        ry: relStartY,
        rx1: relX,
        ry1: relY,
        x: startX,
        y: startY,
        x1: x,
        y1: y,
        description: '',
        name: lineName,
        distance: 0,
      },
    ];

    this.setState({ drawnLines: lines, countingLines: lines });
  }

  clearLines = () => {
    this.setState({ countingLines: [], drawnLines: [], enableDrawing: true });
  };

  onTouchStart = (event) => {
    if (
      this.props.linesCount &&
      this.getCountingLines().length >= parseInt(this.props.linesCount)
    ) {
      this.setState({ enableDrawing: false });
      return;
    }

    const { touches, target } = event;
    if (touches.length > 0) {
      const targetProps = target.getBoundingClientRect();
      this.setState({
        isDrawing: true,
        lastX: touches[0].clientX - targetProps.x,
        lastY: touches[0].clientY - targetProps.y,
      });
    }
  };

  onTouchMove = (event) => {
    if (!this.state.enableDrawing) {
      return;
    }

    const { touches, target } = event;
    if (touches.length > 0) {
      const targetProps = target.getBoundingClientRect();
      const x = touches[0].clientX - targetProps.x;
      const y = touches[0].clientY - targetProps.y;

      this.addTemporaryLine(this.state.lastX, this.state.lastY, x, y);
    }
  };

  onTouchEnd = () => {
    if (!this.state.enableDrawing) {
      return;
    }

    if (!this.state.isDrawing) {
      return;
    }

    this.addLine(
      this.state.temporaryLine.x,
      this.state.temporaryLine.y,
      this.state.temporaryLine.x1,
      this.state.temporaryLine.y1
    );

    this.setState({
      isDrawing: false,
      lastX: null,
      lastY: null,
      temporaryLine: null,
    });
  };

  onMouseDown = (event) => {
    if (
      this.props.linesCount &&
      this.getCountingLines().length >= parseInt(this.props.linesCount)
    ) {
      this.setState({ enableDrawing: false });
      return;
    }

    this.setState({
      isDrawing: true,
      lastX: event.nativeEvent.offsetX,
      lastY: event.nativeEvent.offsetY,
    });
  };

  onMouseMove = (event) => {
    if (!this.state.enableDrawing) {
      return;
    }

    if (this.state.isDrawing) {
      this.addTemporaryLine(
        this.state.lastX,
        this.state.lastY,
        event.nativeEvent.offsetX,
        event.nativeEvent.offsetY
      );
    }
  };

  onMouseUp = (event) => {
    if (!this.state.enableDrawing) {
      return;
    }

    if (
      Math.abs(this.state.lastX - event.pageX) > 5 ||
      Math.abs(this.state.lastY - event.pageY) > 5
    ) {
      this.addLine(
        this.state.lastX,
        this.state.lastY,
        event.nativeEvent.offsetX,
        event.nativeEvent.offsetY
      );
    }

    this.setState({
      isDrawing: false,
      lastX: null,
      lastY: null,
      temporaryLine: null,
    });
  };

  setCountingLines = (lines) => {
    this.setState({ countingLines: lines });
  };

  addTemporaryLine(startX, startY, x, y) {
    const { width, height, countingLines } = this.props;

    let addLinesName = false;
    if (this.props.analysis.type) {
      addLinesName = analysisTypes[this.props.analysis.type].addLinesName;
    }

    const oldDrawnLines = this.state.drawnLines || countingLines;
    const relX = x / width;
    const relY = y / height;
    const relStartX = startX / width;
    const relStartY = startY / height;

    let lineName = '';
    if (addLinesName) {
      lineName = String.fromCharCode(65 + oldDrawnLines.length);
    }

    const temporaryLine = {
      rx: relStartX,
      ry: relStartY,
      rx1: relX,
      ry1: relY,
      x: startX,
      y: startY,
      x1: x,
      y1: y,
      description: '',
      distance: 0,
      name: lineName,
    };
    const lines = [...oldDrawnLines, temporaryLine];

    this.setState({
      countingLines: lines,
      temporaryLine: temporaryLine,
    });
  }

  render() {
    return (
      <>
        <SnapshotImage
          width={this.props.width}
          height={this.props.height}
          hasActionButtons={false}
          onMouseDown={this.onMouseDown}
          onMouseMove={this.onMouseMove}
          onMouseUp={this.onMouseUp}
          onTouchStart={this.onTouchStart}
          onTouchMove={this.onTouchMove}
          onTouchEnd={this.onTouchEnd}
          countingLines={this.getCountingLines()}
          analysis={this.props.analysis}
          setCountingLines={this.setCountingLines}
          snapshotImage={this.props.snapshotImage}
        />
      </>
    );
  }
}

const DynamicSizeDrawableSnapshotImage = DynamicSizeSnapshotHOC(DrawableSnapshotImage);
// const DynamicSizeDrawableSnapshotImage = DrawableSnapshotImage;

export { DynamicSizeDrawableSnapshotImage as DrawableSnapshotImage };
