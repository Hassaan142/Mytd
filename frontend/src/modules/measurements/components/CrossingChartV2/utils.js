import type {
  ChartPlatformData,
  ChartPlatforms,
  MovementData,
  PathAmountTextData,
  PlatformType,
  Side,
} from 'modules/measurements/components/CrossingChartV2/typedefs';
import { COLORS, DIRECTIONS } from 'lib/constants';
import type { CountingSummary, Direction, Point } from 'modules/measurements/typedefs';
import { getOverflowed } from 'modules/app/util';

export const DEFAULT_RADIUS = 70;
export const PATH_AMOUNT_FONT_SIZE = 2.5;
export const GAP_BETWEEN_IN_OUT = 6;

export const getChannelWidthScaleFactor = (nNonZeroCountEdges: number) => {
  switch (nNonZeroCountEdges) {
    case 3:
    case 4:
    case 5:
      return 0.7;
    case 6:
      return 0.6;
    case 2:
    case 7:
      return 0.4;
    case 8:
      return 0.2;
    default:
      return 1;
  }
};

// Translate mathematical coordinates to SVG coordinates
export const translateCoordinatesFunctionGenerator = (center: Point) => {
  return (xy: Point) => [center[0] + xy[0], center[1] - xy[1]];
};

export const getCoordinatesForCircle = (angle: number, r: number) => {
  const rad = (angle * Math.PI) / 180;
  return [r * Math.cos(rad), r * Math.sin(rad)];
};

export const getCoordinatesWithXOffset = (
  startAngle: number,
  radius: number,
  offset: number
): Point => {
  const touchPoint = getCoordinatesForCircle(startAngle, radius);
  const startOffset = getCoordinatesForCircle(90 + startAngle, offset);
  return [touchPoint[0] + startOffset[0], touchPoint[1] + startOffset[1]];
};

export const areDirectionsOpposite = (d1: Direction, d2: Direction) => {
  const i1 = DIRECTIONS.indexOf(d1);
  const i2 = DIRECTIONS.indexOf(d2);
  return Math.max(i1, i2) - Math.min(i1, i2) === 4;
};

export const calculateShortenedLine = (
  point1: Point,
  point2: Point,
  reduceLengthBy: number
): [Point, Point] => {
  const x1 = point1[0];
  const y1 = point1[1];
  const x2 = point2[0];
  const y2 = point2[1];

  // Calculate the original line length
  const originalLength = Math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2);

  // Normalize the direction vector
  const dx = (x2 - x1) / originalLength;
  const dy = (y2 - y1) / originalLength;

  // Shorten the line by moving the endpoints inward
  const newX1 = x1 + dx * (reduceLengthBy / 2);
  const newY1 = y1 + dy * (reduceLengthBy / 2);
  const newX2 = x2 - dx * (reduceLengthBy / 2);
  const newY2 = y2 - dy * (reduceLengthBy / 2);

  return [
    [newX1, newY1],
    [newX2, newY2],
  ];
};

const getConnectionAngleFromEdgeAngle = (angle: number): number => (360 - (angle - 90)) % 360;

const getOffset = (data: MovementData[]) => {
  const lastMovementData =
    data.length &&
    data.reduce((selected, current) =>
      (selected.offset || 0) > (current.offset || 0) ? selected : current
    );

  if (!lastMovementData || !lastMovementData.offset || !lastMovementData.width) return 0;

  return lastMovementData.offset + lastMovementData.width;
};

const getWidths = (
  platform: ChartPlatformData,
  platformType: PlatformType = 'line',
  platformMinWidth: number,
  platformWidthPaddingForBox: number
) => {
  const firstOutgoing = _.sortBy(platform.movement.frontOut, ['offset']).reverse()[0];
  const lastIncoming = _.sortBy(platform.movement.frontIn, ['offset']).reverse()[0];

  const baseOutgoing = firstOutgoing ? firstOutgoing.offset + firstOutgoing.width : 0;
  const baseIncoming = lastIncoming ? lastIncoming.offset + lastIncoming.width : 0;

  let outgoing = baseOutgoing;
  let incoming = baseIncoming;

  if (platformType === 'box') {
    const totalWidth = outgoing + incoming;
    let basePadding = 0;
    if (totalWidth < platformMinWidth) {
      const difference = platformMinWidth - totalWidth;
      basePadding += difference / 2;
    }
    const widthPadding = basePadding + platformWidthPaddingForBox;
    outgoing += widthPadding;
    incoming += widthPadding;
  }

  return {
    baseOutgoing: baseOutgoing,
    outgoing: outgoing,
    baseIncoming: baseIncoming,
    incoming: incoming,
  };
};

const getFrontFacingTextPosition = (
  movement: MovementData,
  lastMovement: MovementData,
  signMultiplier: number
): PathAmountTextData => {
  const xOffset: number = (movement.offset + movement.width / 2) * signMultiplier;
  const x: number = 100 + xOffset;
  const prevX: number = lastMovement?.pathAmountText.x || 0;

  let prevYOffset: number = (lastMovement?.pathAmountText.yOffset || 9) - 9;
  let yOffsetBase: number = Math.abs(x - prevX) > PATH_AMOUNT_FONT_SIZE ? 0 : 4;
  yOffsetBase = yOffsetBase && prevYOffset ? 2 : yOffsetBase;

  return {
    x: x,
    yOffset: 9 - yOffsetBase,
  };
};

const getSideFacingTextPosition = (
  movement: MovementData,
  yBase: number,
  signMultiplier: number,
  incomingWidth: number,
  outgoingWidth: number
): PathAmountTextData => {
  const xOffset = movement.side === 'left' ? -incomingWidth + 7 : outgoingWidth - 7;
  const x = 100 + xOffset;

  let yOffsetBase = ((movement.offset + movement.width) / 2) * signMultiplier;
  let yOffset = yBase + yOffsetBase;
  return {
    x: x,
    yOffset: yOffset,
  };
};

export const updateRemainingPlatformData = (
  platforms: ChartPlatforms,
  platformMaxWidth: number,
  sidesMaxWidth: number,
  channelWidthScale: number,
  platformType: PlatformType,
  platformMinWidth: number,
  platformWidthPaddingForBox: number,
  wallHeight: number,
  radius: number,
  chartXCenter: number
): ChartPlatforms => {
  const gapBetweenChannels = platforms.gapBetweenConnections;

  // Calculate sample width for front
  // TODO: In future, only calculate for this side
  const totalMovementInFront = platforms.totalMovement;
  const frontFacingSampleWidth = totalMovementInFront ? platformMaxWidth / totalMovementInFront : 0;

  // TODO Calculate sample width for sides
  const sideFacingSampleWidth = frontFacingSampleWidth;

  // Calculate data related to width and offsets
  // This method automatically sorts the directions on the front flat face correctly
  for (let outer = 0; outer < DIRECTIONS.length; outer++) {
    for (let inner = 0; inner < DIRECTIONS.length; inner++) {
      const origin: ChartPlatformData = platforms.platforms[DIRECTIONS[inner]];
      const destination: ChartPlatformData =
        platforms.platforms[getOverflowed(DIRECTIONS, inner + outer)];

      if (!origin || !destination || origin.direction === destination.direction) continue;

      const outgoingTraffic = origin.rawMovementData.frontOut[destination.direction];
      const incomingTraffic = destination.rawMovementData.frontIn[origin.direction];

      if (!outgoingTraffic && !incomingTraffic) continue;

      const channelWidth = outgoingTraffic * frontFacingSampleWidth * channelWidthScale;

      let oOffset = getOffset(origin.movement.frontOut);
      let iOffset = getOffset(destination.movement.frontIn);

      if (areDirectionsOpposite(origin.direction, destination.direction)) {
        iOffset = Math.max(iOffset, oOffset);
        oOffset = Math.max(iOffset, oOffset);
      }

      origin.movement.frontOut.push({
        name: destination.name,
        direction: destination.direction,
        count: outgoingTraffic,
        width: channelWidth,
        offset: oOffset + gapBetweenChannels,
        side: 'front',
      });
      destination.movement.frontIn.push({
        name: origin.name,
        direction: origin.direction,
        count: outgoingTraffic,
        width: channelWidth,
        offset: iOffset + gapBetweenChannels,
        side: 'front',
      });
    }
  }

  platforms.platformList.forEach((origin) => {
    if (origin.rawMovementData.leftOut) {
      const destination = platforms.platforms[origin.neighbors[0]];

      const outgoingTraffic = origin.rawMovementData.leftOut;
      let channelWidth = outgoingTraffic * sideFacingSampleWidth * channelWidthScale;
      // Remove this constraint once we are calculating custom sample width for sides
      if (channelWidth > sidesMaxWidth / 2) channelWidth = sidesMaxWidth / 2;

      origin.movement.leftOut = {
        name: destination.name,
        direction: destination.direction,
        count: outgoingTraffic,
        width: channelWidth,
        offset: gapBetweenChannels,
        side: 'left',
      };
      destination.movement.rightIn = {
        name: origin.name,
        direction: origin.direction,
        count: outgoingTraffic,
        width: channelWidth,
        offset: gapBetweenChannels,
        side: 'right',
      };
    }
    if (origin.rawMovementData.rightOut) {
      const destination = platforms.platforms[origin.neighbors[1]];

      const outgoingTraffic = origin.rawMovementData.rightOut;
      let channelWidth = outgoingTraffic * sideFacingSampleWidth * channelWidthScale;
      // Remove this constraint once we are calculating custom sample width for sides
      if (channelWidth > sidesMaxWidth / 2) channelWidth = sidesMaxWidth / 2;

      origin.movement.rightOut = {
        name: destination.name,
        direction: destination.direction,
        count: outgoingTraffic,
        width: channelWidth,
        offset: gapBetweenChannels,
        side: 'right',
      };
      destination.movement.leftIn = {
        name: origin.name,
        direction: origin.direction,
        count: outgoingTraffic,
        width: channelWidth,
        offset: gapBetweenChannels,
        side: 'left',
      };
    }
  });

  platforms.platformList.forEach((platform, index) => {
    // Calculate total and padded widths
    const { baseOutgoing, outgoing, baseIncoming, incoming } = getWidths(
      platform,
      platformType,
      platformMinWidth,
      platformWidthPaddingForBox
    );
    platform.baseOutgoingWidth = baseOutgoing;
    platform.outgoingWidth = outgoing;
    platform.baseIncomingWidth = baseIncoming;
    platform.incomingWidth = incoming;

    // Calculate path amount text configuration
    // Front face movement
    let lastMovement: MovementData = null;

    platform.movement.frontOut.forEach((movement) => {
      movement.pathAmountText = getFrontFacingTextPosition(movement, lastMovement, -1);
      lastMovement = movement;
    });

    platform.movement.frontIn.forEach((movement) => {
      movement.pathAmountText = getFrontFacingTextPosition(movement, lastMovement, 1);
      lastMovement = movement;
    });

    // LeftMovement
    const platformBaseYLocation = 100 - radius; // lowest point
    const platformWallYLocation = platformBaseYLocation - wallHeight; // highest point
    const yBaseForSides = (platformBaseYLocation - platformWallYLocation) / 2; // center point

    if (platform.movement.leftOut) {
      const movement = platform.movement.leftOut;
      movement.pathAmountText = getSideFacingTextPosition(
        movement,
        yBaseForSides,
        1,
        platform.incomingWidth,
        platform.outgoingWidth
      );
    }
    if (platform.movement.leftIn) {
      const movement = platform.movement.leftIn;
      movement.pathAmountText = getSideFacingTextPosition(
        movement,
        yBaseForSides,
        -1,
        platform.incomingWidth,
        platform.outgoingWidth
      );
    }
    if (platform.movement.rightOut) {
      const movement = platform.movement.rightOut;
      movement.pathAmountText = getSideFacingTextPosition(
        movement,
        yBaseForSides,
        -1,
        platform.incomingWidth,
        platform.outgoingWidth
      );
    }
    if (platform.movement.rightIn) {
      const movement = platform.movement.rightIn;
      movement.pathAmountText = getSideFacingTextPosition(
        movement,
        yBaseForSides,
        1,
        platform.incomingWidth,
        platform.outgoingWidth
      );
    }

    // Set angle
    platform.angle = DIRECTIONS.indexOf(platform.direction) * 45;
    platform.connectionAngle = getConnectionAngleFromEdgeAngle(platform.angle);

    // Set color
    platform.color = COLORS[index];

    platform.xLeft = chartXCenter - platform.outgoingWidth;
    platform.xRight = chartXCenter + platform.incomingWidth;
  });

  return platforms;
};

export const getDirectionsInCountingSummary = (edgesData: CountingSummary): Direction[] => {
  const directions: Direction[] = [];
  Object.values(edgesData).map((counts) =>
    Object.keys(counts).map(
      (direction) => !directions.includes(direction) && directions.push(direction)
    )
  );
  return directions;
};
