import type { Direction, Point } from 'modules/measurements/typedefs';
import _ from 'lodash';
import type { FlowStatus } from 'flow-coverage-report/src/lib/flow';
import { width } from 'moment';
import { GAP_BETWEEN_IN_OUT } from 'modules/measurements/components/CrossingChartV2/utils';

export type FlowDirection = 'in' | 'out' | 'both';
export type TrafficFlowActiveState = 'active' | 'inactive' | 'normal';

export type Side = 'front' | 'left' | 'right';

export type SpaciousSide = 'left' | 'right' | 'both';

export type PlatformType = 'line' | 'box';

export type TooltipType = 'near-neighbor';

export type PathAmountTextData = {
  x: number,
  yOffset: 0 | 2 | 4,
};

export type SurfaceCoordinates = {
  middleConnectionPoints: [Point, Point],
  dashAnimatingPoints: [Point, Point],
  polygonPoints: [Point, Point, Point, Point],
};

export type MovementData = {
  name: string,
  direction: Direction,

  count: number,
  offset: number,
  padding: number, // Mirrored on both sides
  width: number,
  side: Side,
  pathAmountText: PathAmountTextData,
};

interface IChartPlatformData {
  name: string;
  direction: Direction;
  angle: number;
  connectionAngle: number;

  xLeft: number;
  xRight: number;

  baseOutgoingWidth: number;
  outgoingWidth: number;
  baseIncomingWidth: number;
  incomingWidth: number;

  neighbors: [string, string];
  color: string;
  totalWidth: number;
  halfWidth: number;
  gapBetweenConnections: number;
  middleGap: number;
  movement: {
    totalIn: number,
    totalOut: number,
    data: MovementData[],
  };
}

export class ChartPlatformData implements IChartPlatformData {
  // The goal of this class was to be able to make changes in-place (in-memory) but as much as I try, JS v8 engine
  // or React will simply make it impossible for us to store and change array data in-memory. This results in copies
  // upon copies which breaks the whole purpose of trying to encapsulate this in a class instead of using a
  // json-only object in the first place

  name: string;
  direction: Direction;
  angle: number;
  connectionAngle: number;

  xLeft: number;
  xRight: number;

  baseOutgoingWidth: number;
  outgoingWidth: number;
  baseIncomingWidth: number;
  incomingWidth: number;

  neighbors: [string, string];
  color: string;
  gapBetweenConnections: number;
  middleGap: number;
  movement: {
    totalIn: number,
    frontIn: MovementData[],
    leftIn: MovementData,
    rightIn: MovementData,

    totalOut: number,
    totalOutInFront: 0,
    frontOut: MovementData[],
    leftOut: MovementData,
    rightOut: MovementData,
  } = {
    totalIn: 0,
    frontIn: [],
    leftIn: null,
    rightIn: null,

    totalOut: 0,
    totalOutInFront: 0,
    frontOut: [],
    leftOut: null,
    rightOut: null,
  };
  rawMovementData: {
    frontIn: { [direction: string]: number },
    frontOut: { [direction: string]: number },
    leftOut: number,
    rightOut: number,
  } = { frontIn: {}, frontOut: {} };

  constructor(name: string, direction: Direction) {
    this.name = name;
    this.direction = direction;
  }

  get totalWidth(): number {
    return (
      this.movement.frontIn.reduce((total, movement) => {
        return total + movement.width + this.gapBetweenConnections;
      }, 0) +
      this.middleGap +
      this.movement.frontOut.reduce((total, movement) => {
        return total + movement.width + this.gapBetweenConnections;
      }, 0)
    );
  }

  get halfWidth(): number {
    return this.totalWidth / 2;
  }
}

interface IChartPlatforms {
  platforms: { [direction: string]: ChartPlatformData };
  gapBetweenConnections: number;
  middleGap: number;
}

export class ChartPlatforms implements IChartPlatforms {
  platforms: { [direction: string]: ChartPlatformData } = {};

  constructor(directionToNameEntries: [Direction, string][]) {
    directionToNameEntries.forEach(([direction: Direction, stationName: string]) => {
      this.platforms[direction] = new ChartPlatformData(stationName, direction);
    });
  }

  get platformList(): ChartPlatformData[] {
    return _.values(this.platforms);
  }

  get nNonZeroCountEdges(): number {
    return this.platformList.filter(
      (platform) => platform.movement.totalIn || platform.movement.totalOut
    ).length;
  }

  get totalMovementInFront(): number {
    return this.platformList.reduce(
      (total: number, platform: ChartPlatformData) => total + platform.movement.totalOutInFront,
      0
    );
  }

  get totalMovement(): number {
    return this.platformList.reduce(
      (total: number, platform: ChartPlatformData) => total + platform.movement.totalOut,
      0
    );
  }

  get nPlatforms() {
    return this.platformList.length;
  }

  setGapBetweenConnections = (gap: number) => {
    this.gapBetweenConnections = gap;
    this.platformList.forEach((platform) => (platform.gapBetweenConnections = gap));
  };
  setMiddleGap = (middleGap: number) => {
    this.middleGap = middleGap;
    this.platformList.forEach((platform) => (platform.middleGap = middleGap));
  };
}
