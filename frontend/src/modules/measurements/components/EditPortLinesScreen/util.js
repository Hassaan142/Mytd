//@flow
import analysisTypes from './analysisTypes';
import type { PortLine } from 'modules/measurements/typedefs';

export type RenderLineProps = {
  portLines: PortLine[],
  extraLines?: PortLine[],
  snapshotImage: string,
  analysisType: string,
  width: number,
  height: number,
};

const drawLine = (
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  stopX: number,
  stopY: number,
  color: string
) => {
  ctx.strokeStyle = color;
  ctx.lineWidth = 5;
  ctx.beginPath();
  ctx.moveTo(x, y);
  ctx.lineTo(stopX, stopY);
  ctx.closePath();
  ctx.stroke();
};

const drawLineName = (
  ctx: CanvasRenderingContext2D,
  x1: number,
  y1: number,
  x2: number,
  y2: number,
  color: string,
  lineName: string
) => {
  ctx.fillStyle = color;
  ctx.fillText(lineName, x1 + (x2 - x1) / 2, y1 + (y2 - y1) / 2);
};

const drawCircle = (ctx: CanvasRenderingContext2D, x: number, y: number) => {
  ctx.fillStyle = 'rgba(255,255,255,.5)';
  ctx.beginPath();
  ctx.arc(x, y, 10, 0, 2 * Math.PI, false);
  ctx.fill();
};

const drawPolygon = (ctx, points) => {
  ctx.fillStyle = 'rgba(0,0,0,.5)';
  ctx.beginPath();

  for (const point of points) {
    if (points.indexOf(point) === 0) {
      ctx.moveTo(point.absoluteCoordinates.x1, point.absoluteCoordinates.y1);
    } else {
      ctx.lineTo(point.absoluteCoordinates.x1, point.absoluteCoordinates.y1);
    }
  }

  if (points.length >= 1) {
    ctx.lineTo(
      points[points.length - 1].absoluteCoordinates.x2,
      points[points.length - 1].absoluteCoordinates.y2
    );
  }

  ctx.closePath();
  ctx.fill();
};

export const canvasRenderLines = (
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  props: RenderLineProps,
  onCanvasLoaded: CanvasRenderingContext2D => void
) => {
  const { portLines, extraLines = {}, snapshotImage, analysisType, isDrawing } = props;

  if (!snapshotImage) {
    return;
  }

  const defaultColor = '#ff0000';
  const linesCount = analysisTypes[analysisType] ? analysisTypes[analysisType].linesCount : 0;
  const linesColor = analysisTypes[analysisType]
    ? analysisTypes[analysisType].linesColor
    : defaultColor;
  const extraLinesColor = analysisTypes[analysisType]
    ? analysisTypes[analysisType].extraLinesColor
      ? analysisTypes[analysisType].extraLinesColor
      : defaultColor
    : defaultColor;

  ctx.font = 'bold 36px sans';
  ctx.lineWidth = 1;
  const background = new Image();
  background.src = snapshotImage;
  background.onload = () => {
    const canvasWidth = ctx.canvas.width;
    const canvasHeight = ctx.canvas.height;
    ctx.drawImage(background, 0, 0, canvasWidth, canvasHeight);

    // Calculate Absolute Coordinates
    portLines.map(line => {
      if (!line.absoluteCoordinates) {
        line.absoluteCoordinates = {
          x1: line.x1 * canvasWidth,
          y1: line.y1 * canvasHeight,
          x2: line.x2 * canvasWidth,
          y2: line.y2 * canvasHeight,
        };
        return line;
      }
      return true;
    });
    analysisType === 'speed' &&
      extraLines &&
      extraLines.length > 0 &&
      extraLines.map(line => {
        if (!line.absoluteCoordinates) {
          line.absoluteCoordinates = {
            x1: line.x1 * canvasWidth,
            y1: line.y1 * canvasHeight,
            x2: line.x2 * canvasWidth,
            y2: line.y2 * canvasHeight,
          };
          return line;
        }
        return true;
      });

    if (analysisType === 'traffic') drawPolygon(ctx, portLines);

    // Draw Extra Lines
    analysisType === 'speed' &&
      extraLines &&
      extraLines.length > 0 &&
      extraLines.map((line: PortLine) => {
        const x1 = line.absoluteCoordinates.x1;
        const y1 = line.absoluteCoordinates.y1;
        const x2 = line.absoluteCoordinates.x2;
        const y2 = line.absoluteCoordinates.y2;
        drawLine(ctx, x1, y1, x2, y2, extraLinesColor);
        drawLineName(ctx, x1, y1, x2, y2, '#000000', line.name);
        return true;
      });

    portLines.map((line: PortLine, i) => {
      if (i >= linesCount) {
        return false;
      }

      const x1 = line.absoluteCoordinates.x1;
      const y1 = line.absoluteCoordinates.y1;
      const x2 = line.absoluteCoordinates.x2;
      const y2 = line.absoluteCoordinates.y2;
      if ((isDrawing && i >= portLines.length - 1) || analysisType === 'speed')
        drawLine(ctx, x1, y1, x2, y2, linesColor);
      drawLineName(ctx, x1, y1, x2, y2, '#000000', line.name);
      drawCircle(ctx, x1, y1);
      if (analysisType === 'speed') drawCircle(ctx, x2, y2);
      return true;
    });

    onCanvasLoaded(ctx);
  };
};

export const get_intersection_point = (x1, y1, x2, y2, x3, y3, x4, y4) => {
  // Solution Taken From: http://paulbourke.net/geometry/pointlineplane/javascript.txt

  // Check if none of the lines are of length 0
  if ((x1 === x2 && y1 === y2) || (x3 === x4 && y3 === y4)) {
    return false;
  }

  let denominator = (y4 - y3) * (x2 - x1) - (x4 - x3) * (y2 - y1);

  // Lines are parallel
  if (denominator === 0) {
    return false;
  }

  let ua = ((x4 - x3) * (y1 - y3) - (y4 - y3) * (x1 - x3)) / denominator;
  let ub = ((x2 - x1) * (y1 - y3) - (y2 - y1) * (x1 - x3)) / denominator;

  // is the intersection along the segments
  if (ua < 0 || ua > 1 || ub < 0 || ub > 1) {
    return false;
  }

  // Return a object with the x and y coordinates of the intersection
  let x = x1 + ua * (x2 - x1);
  let y = y1 + ua * (y2 - y1);

  return { x, y };
};
