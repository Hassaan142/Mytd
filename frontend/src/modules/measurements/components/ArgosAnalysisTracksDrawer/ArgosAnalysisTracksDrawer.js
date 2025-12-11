//@flow
import React, { useEffect, useRef, useState } from 'react';
import { fabric } from 'fabric';
import type { ArgosAnalysisTrackObjects } from '../../typedefs';
import { VEHICLE_CLASSES_COLORS } from 'lib/constants';

type Props = {
  appbarOffset: number,
  width: number,
  height: number,
  analysisTracks: ArgosAnalysisTrackObjects,
  drawPoints?: boolean,
};

const ArgosAnalysisTracksDrawer = (props: Props) => {
  const { width, height, appbarOffset, analysisTracks, drawPoints = false } = props;
  const analysisTracksCanvasRef: { current: HTMLCanvasElement } = useRef(null);
  const [canvas: fabric.Canvas, setCanvas] = useState();

  useEffect(() => {
    !canvas &&
      analysisTracksCanvasRef.current &&
      setCanvas(
        new fabric.Canvas(analysisTracksCanvasRef.current, {
          selection: false,
          interactive: false,
        })
      );
  }, [canvas]);

  // Update canvas size when width changes
  useEffect(() => {
    if (!canvas) return;
    canvas.setWidth(width);
    canvas.setHeight(height);
  }, [canvas, width, height]);

  // Drawing logic
  useEffect(() => {
    if (!analysisTracks.length || !canvas) return;

    canvas.clear();
    analysisTracks.forEach((track) => {
      const absoluteCoordinatePoints = track.trackData.points.map((point) => ({
        x: point.positionX,
        y: point.positionY,
      }));
      const relativeCoordinatesPoints = absoluteCoordinatePoints.map(({ x, y }) => ({
        x: x * width,
        y: y * height,
      }));

      const classColor = VEHICLE_CLASSES_COLORS[track.vehicleClass];
      canvas.add(
        new fabric.Polyline(relativeCoordinatesPoints, {
          selectable: false,
          stroke: classColor,
          strokeWidth: 1,
          originX: 'center',
          originY: 'center',
          evented: false,
          fill: null,
          opacity: 0.25,
        }),
        ...(drawPoints
          ? relativeCoordinatesPoints.map(
              ({ x, y }) =>
                new fabric.Circle({
                  left: x,
                  top: y,
                  radius: 2,
                  fill: classColor,
                  originX: 'center',
                  originY: 'center',
                  evented: false,
                  opacity: 0.25,
                })
            )
          : [])
      );
    });
  }, [analysisTracks, canvas, drawPoints, height, width]);

  // Let's unmount gracefully
  useEffect(() => {
    const clearCanvas = () => canvas.clear();
    return () => canvas && clearCanvas();
  }, [canvas]);

  return (
    <div
      style={{
        width,
        height,
        position: 'absolute',
        marginTop: appbarOffset,
        zIndex: 5,
        background: null,
        opacity: 1,
        pointerEvents: 'none',
      }}
    >
      <canvas id="c" ref={analysisTracksCanvasRef} width={width} height={height} />
    </div>
  );
};

export default ArgosAnalysisTracksDrawer;
