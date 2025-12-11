//@flow
import sortBy from 'lodash/sortBy';
import get from 'lodash/get';
import set from 'lodash/set';
import { DIRECTIONS } from 'lib/constants';
import type { EdgeData, EdgeTraffic, Direction, Point } from 'modules/measurements/typedefs';

export const connectionAngleFromEdgeAngle = (angle: number): number => (360 - (angle - 90)) % 360;

export const getOverflowed = <T>(arr: Array<T>, index: number): T =>
  index < arr.length ? arr[index] : arr[index % arr.length];

const isOpposite = (d1: Direction, d2: Direction) => {
  const i1 = DIRECTIONS.indexOf(d1);
  const i2 = DIRECTIONS.indexOf(d2);
  return Math.max(i1, i2) - Math.min(i1, i2) === 4;
};

export const getEdgeDataSum = (obj: any) =>
  Object.values(obj).reduce(
    (acc, val) => acc + (typeof val === 'object' ? getEdgeDataSum(val) : val),
    0
  );

export const getEdgeOffsets = (
  edgesData: EdgeData,
  scaleFactor: number = 1,
  gap: number = 0
): EdgeTraffic => {
  const sum = getEdgeDataSum(edgesData || {});
  const sampleWidth = sum ? 100 / sum : 0;
  const result = {};

  const getOffset = data => {
    const lastDirection = Object.keys(data).reduce((a, b) =>
      data[a].offset > data[b].offset ? a : b
    );
    return data[lastDirection].offset + data[lastDirection].width;
  };

  DIRECTIONS.forEach((_, outerIndex) => {
    DIRECTIONS.forEach((_, innerIndex) => {
      const fromEdge = DIRECTIONS[innerIndex];
      const toEdge = getOverflowed(DIRECTIONS, innerIndex + outerIndex);
      const outgoingTraffic = get(edgesData, `${fromEdge}.${toEdge}`, null);
      const incomingTraffic = get(edgesData, `${toEdge}.${fromEdge}`, null);

      if (outgoingTraffic || incomingTraffic) {
        const width = outgoingTraffic * sampleWidth * scaleFactor;
        const { [fromEdge]: { out: outData = {} } = {} } = result;
        const { [toEdge]: { in: inData = {} } = {} } = result;

        let oOffset = Object.keys(outData).length === 0 ? 0 : getOffset(outData);
        let iOffset = Object.keys(inData).length === 0 ? 0 : getOffset(inData);

        if (isOpposite(fromEdge, toEdge)) {
          iOffset = Math.max(iOffset, oOffset);
          oOffset = Math.max(iOffset, oOffset);
        }

        set(result, `${fromEdge}.out.${toEdge}`, {
          offset: oOffset + gap,
          width,
          amount: outgoingTraffic,
        });
        set(result, `${toEdge}.in.${fromEdge}`, {
          offset: iOffset + gap,
          width,
          amount: outgoingTraffic,
        });
      }
    });
  });
  return result;
};

export const getEdgeWidths = (edge: Direction, edgeData: EdgeTraffic) => {
  const outgoing =
    edgeData[edge].out[[...sortBy(Object.keys(edgeData[edge].out), ['offset']).reverse()].shift()];
  const incoming =
    edgeData[edge].in[[...sortBy(Object.keys(edgeData[edge].in), ['offset']).reverse()].shift()];

  return {
    in: incoming !== undefined ? incoming.offset + incoming.width : 0,
    out: outgoing !== undefined ? outgoing.offset + outgoing.width : 0,
  };
};

export const getXY = (angle: number, r: number) => {
  const rad = (angle * Math.PI) / 180;
  return [r * Math.cos(rad), r * Math.sin(rad)];
};

export const getAngleDegrees = (p: Point) => (Math.atan2(p[1], p[0]) * 180) / Math.PI;

export const radians = (degrees: number) => degrees * (Math.PI / 180);

export const getXYWithXOffset = (startAngle: number, radius: number, offset: number) => {
  const touchPoint = getXY(startAngle, radius);
  const startOffset = getXY(90 + startAngle, offset);
  return [touchPoint[0] + startOffset[0], touchPoint[1] + startOffset[1]];
};

export const getTotalIncoming = (direction: Direction, edgeData: EdgeData): number =>
  edgeData[direction]
    ? Object.keys(edgeData[direction]).reduce(
        (acc, outEdge: Direction) => acc + get(edgeData, `${direction}.${outEdge}`, 0),
        0
      )
    : 0;

export const getTotalOutgoing = (direction: Direction, edgeData: EdgeData): number =>
  Object.keys(edgeData).reduce(
    (acc, outEdge: Direction) => acc + get(edgeData, `${outEdge}.${direction}`, 0),
    0
  );

// Translate mathematical coordinates to SVG coordinates
export const translateCoordinates = (center: [number, number]) => {
  return (xy: [number, number]) => [center[0] + xy[0], center[1] - xy[1]];
};

export const distance = (p1: Point, p2: Point) =>
  Math.sqrt(Math.pow(p2[0] - p1[0], 2) + Math.pow(p2[1] - p1[1], 2));

export const getPerpendicularParams = (p: Point, angle: number): [number, number] => {
  const slope = Math.tan(radians(angle));
  const intercept = p[1] - slope * p[0];
  return [slope, intercept];
};

export const lineIntersection = (
  slope1: number,
  intercept1: number,
  slope2: number,
  intercept2: number
): ?Point => [
  (intercept2 - intercept1) / (slope1 - slope2),
  (slope1 * intercept2 - slope2 * intercept1) / (slope1 - slope2),
];

export const rotate = (pCenter: Point, p: Point, angle: number): Point => {
  const [cx, cy] = pCenter;
  const [px, py] = p;
  const rad = radians(angle);
  const qx = cx + Math.cos(rad) * (px - cx) - Math.sin(rad) * (py - cy);
  const qy = cy + Math.sin(rad) * (px - cx) + Math.cos(rad) * (py - cy);
  return [qx, qy];
};
