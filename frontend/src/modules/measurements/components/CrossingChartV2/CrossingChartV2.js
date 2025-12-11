import type {
  ChartPlatformData,
  MovementData,
  SpaciousSide,
  TooltipType,
} from 'modules/measurements/components/CrossingChartV2/typedefs';
import {
  ChartPlatforms,
  FlowDirection,
  PlatformType,
  SurfaceCoordinates,
  TrafficFlowActiveState,
} from 'modules/measurements/components/CrossingChartV2/typedefs';
import Platform from 'modules/measurements/components/CrossingChartV2/Platform';
import { Fragment, useEffect, useMemo, useRef, useState } from 'react';
import {
  areDirectionsOpposite,
  calculateShortenedLine,
  DEFAULT_RADIUS,
  getChannelWidthScaleFactor,
  getCoordinatesWithXOffset,
  translateCoordinatesFunctionGenerator,
  updateRemainingPlatformData,
} from 'modules/measurements/components/CrossingChartV2/utils';
import 'modules/measurements/components/CrossingChartV2/styles.css';
import TrafficFlow from 'modules/measurements/components/CrossingChartV2/TrafficFlow';
import type { Direction, Point } from 'modules/measurements/typedefs';
import ChartTooltip from 'modules/measurements/components/CrossingChartV2/ChartTooltip';
import { MutableRefObject } from 'react';
import { Header } from 'semantic-ui-react';
import { T } from 'lib/lioness';

type Props = {
  initialPlatforms: ChartPlatforms,
  crossingChartTitle: string,
  width?: number,
  height?: number,
  platformType?: PlatformType,
  spaceForGaps?: number,
  tooltipType?: TooltipType,
  spaciousSide?: SpaciousSide,
  radius?: number,
};

const CrossingChartV2 = (props: Props) => {
  const {
    width = 200,
    height = 200,
    platformType = 'line',
    initialPlatforms,
    spaceForGaps = 3,
    crossingChartTitle = 'Crossing Chart',
    tooltipType = 'near-neighbor',
    spaciousSide = 'both',
    radius = DEFAULT_RADIUS,
  } = props;

  const xCenter = useMemo(() => width / 2, [width]);
  const yCenter = useMemo(() => height / 2, [height]);

  const platformMinWidth = 32;
  const platformWidthPaddingForBox = 5;
  const wallHeight = 25;

  const platformMaxWidth = 70;
  const sidesMaxWidth = wallHeight - 2;

  // Y locations for box manipulation
  const yBase = yCenter - radius;
  const yBoxTop = yBase - wallHeight; // highest point
  const yOffsetFromBase = (yBase - yBoxTop) / 2;
  const yMiddle = yBase - yOffsetFromBase;

  const translateFunction = translateCoordinatesFunctionGenerator([xCenter, yCenter]);

  const [platforms: ChartPlatforms, setPlatforms] = useState(null);
  const [activePlatformDirection: Direction, setActivePlatformDirection] = useState(null);
  const [activeFlow: FlowDirection, setActiveFlow] = useState(null);
  const [cursorPosition: Point, setCursorPosition] = useState([null, null]);
  const [innerDivSize: Point, setInnerDivSize] = useState([null, null]);
  const innerDiv: MutableRefObject<HTMLDivElement> = useRef(null);

  const activatePlatform = (platformDirection: Direction, flow: FlowDirection) => {
    setActivePlatformDirection((oldPlatform) => {
      return oldPlatform === platformDirection ? oldPlatform : platformDirection;
    });
    activeFlow !== flow && setActiveFlow(flow);
  };

  const getEdgeCoordinates = (
    outgoingMovement: MovementData,
    outgoingPlatform: ChartPlatformData,
    incomingMovement: MovementData,
    incomingPlatform: ChartPlatformData,
    angleFrom: number,
    angleTo: number
  ): SurfaceCoordinates => {
    const halfWidth = outgoingMovement.width / 2;
    const movementWidth = outgoingMovement.width;

    if (outgoingMovement.side === 'right') {
      const start = getCoordinatesWithXOffset(
        angleFrom,
        radius + yOffsetFromBase - (outgoingMovement.offset + halfWidth),
        -outgoingPlatform.incomingWidth
      );
      const end = getCoordinatesWithXOffset(
        angleTo,
        radius + yOffsetFromBase - (incomingMovement.offset + halfWidth),
        incomingPlatform.outgoingWidth
      );

      return {
        middleConnectionPoints: [start, end],
        dashAnimatingPoints: calculateShortenedLine(start, end, halfWidth),
        polygonPoints: [
          getCoordinatesWithXOffset(
            angleFrom,
            radius + yOffsetFromBase - outgoingMovement.offset,
            -outgoingPlatform.incomingWidth
          ),
          getCoordinatesWithXOffset(
            angleFrom,
            radius + yOffsetFromBase - (outgoingMovement.offset + movementWidth),
            -outgoingPlatform.incomingWidth
          ),
          getCoordinatesWithXOffset(
            angleTo,
            radius + yOffsetFromBase - (incomingMovement.offset + movementWidth),
            incomingPlatform.outgoingWidth
          ),
          getCoordinatesWithXOffset(
            angleTo,
            radius + yOffsetFromBase - incomingMovement.offset,
            incomingPlatform.outgoingWidth
          ),
          getCoordinatesWithXOffset(
            angleFrom,
            radius + yOffsetFromBase - outgoingMovement.offset,
            -outgoingPlatform.incomingWidth
          ),
        ],
      };
    }
    if (outgoingMovement.side === 'left') {
      const start = getCoordinatesWithXOffset(
        angleFrom,
        radius + yOffsetFromBase + (outgoingMovement.offset + halfWidth),
        outgoingPlatform.outgoingWidth
      );
      const end = getCoordinatesWithXOffset(
        angleTo,
        radius + yOffsetFromBase + (incomingMovement.offset + halfWidth),
        -incomingPlatform.incomingWidth
      );

      return {
        middleConnectionPoints: [start, end],
        dashAnimatingPoints: calculateShortenedLine(start, end, halfWidth),
        polygonPoints: [
          getCoordinatesWithXOffset(
            angleFrom,
            radius + yOffsetFromBase + outgoingMovement.offset,
            outgoingPlatform.outgoingWidth
          ),
          getCoordinatesWithXOffset(
            angleFrom,
            radius + yOffsetFromBase + (outgoingMovement.offset + movementWidth),
            outgoingPlatform.outgoingWidth
          ),
          getCoordinatesWithXOffset(
            angleTo,
            radius + yOffsetFromBase + (incomingMovement.offset + movementWidth),
            -incomingPlatform.incomingWidth
          ),
          getCoordinatesWithXOffset(
            angleTo,
            radius + yOffsetFromBase + incomingMovement.offset,
            -incomingPlatform.incomingWidth
          ),
          getCoordinatesWithXOffset(
            angleFrom,
            radius + yOffsetFromBase + outgoingMovement.offset,
            outgoingPlatform.outgoingWidth
          ),
        ],
      };
    }

    const start = getCoordinatesWithXOffset(angleFrom, radius, outgoingMovement.offset + halfWidth);
    const end = getCoordinatesWithXOffset(angleTo, radius, -(incomingMovement.offset + halfWidth));
    return {
      middleConnectionPoints: [start, end],
      dashAnimatingPoints: calculateShortenedLine(start, end, halfWidth),
      polygonPoints: [
        getCoordinatesWithXOffset(angleFrom, radius, outgoingMovement.offset),
        getCoordinatesWithXOffset(angleFrom, radius, outgoingMovement.offset + movementWidth),
        getCoordinatesWithXOffset(angleTo, radius, -incomingMovement.offset - movementWidth),
        getCoordinatesWithXOffset(angleTo, radius, -incomingMovement.offset),
        getCoordinatesWithXOffset(angleFrom, radius, outgoingMovement.offset),
      ],
    };
  };

  const getEdgeActiveState = (from: Direction, to: Direction): TrafficFlowActiveState => {
    return activePlatformDirection === to ||
      (activePlatformDirection === from && activeFlow === 'both') ||
      (activeFlow === 'out' && activePlatformDirection === from) ||
      (activeFlow === 'in' && activePlatformDirection === to)
      ? 'active'
      : activePlatformDirection
        ? 'inactive'
        : 'normal';
  };

  const updateCursorPosition = (e: MouseEvent) => {
    if (activeFlow !== 'both') return;
    const { x, y, width, height } = innerDiv.current.getBoundingClientRect();
    setCursorPosition([e.clientX - x, e.clientY - y]);
    setInnerDivSize([width, height]);
  };

  const renderTooltip = () => {
    const platform = activePlatformDirection && platforms?.platforms[activePlatformDirection];

    if (!platform) return;

    if (tooltipType === 'near-neighbor') {
      const leftDirection = platform.neighbors[0];
      const rightDirection = platform.neighbors[1];

      let leftOutgoing: number;
      let leftIncoming: number;
      const leftIsOppositeDirection = areDirectionsOpposite(platform.direction, leftDirection);
      if (leftIsOppositeDirection) {
        leftOutgoing = platform.rawMovementData.frontOut[leftDirection];
        leftIncoming =
          platforms.platforms[leftDirection].rawMovementData.frontOut[platform.direction];
      } else {
        leftOutgoing = platform.rawMovementData.leftOut;
        leftIncoming = platforms.platforms[leftDirection].rawMovementData.rightOut;
      }

      let rightOutgoing: number;
      let rightIncoming: number;
      const rightIsOppositeDirection = areDirectionsOpposite(platform.direction, rightDirection);
      if (rightIsOppositeDirection) {
        rightOutgoing = platform.rawMovementData.frontOut[rightDirection];
        rightIncoming =
          platforms.platforms[rightDirection].rawMovementData.frontOut[platform.direction];
      } else {
        rightOutgoing = platform.rawMovementData.rightOut;
        rightIncoming = platforms.platforms[rightDirection].rawMovementData.leftOut;
      }
      return (
        <div style={{ width: 200, border: '1px solid black', padding: 8 }}>
          <Header size="tiny">
            {<T>Left Neighbor</T>}: {leftDirection}
          </Header>
          <ul>
            <li>
              <T>Outgoing</T>: {leftOutgoing}
            </li>
            <li>
              <T>Incoming</T>: {leftIncoming}
            </li>
          </ul>
          <Header size="tiny">
            {<T>Right Neighbor</T>}: {rightDirection}
          </Header>
          <ul>
            <li>
              <T>Outgoing</T>: {rightOutgoing}
            </li>
            <li>
              <T>Incoming</T>: {rightIncoming}
            </li>
          </ul>
        </div>
      );
    }

    // Add more data representation styles here
    return <></>;
  };

  useEffect(() => {
    if (!initialPlatforms || _.isEmpty(initialPlatforms)) return;

    const channelWidthScale = getChannelWidthScaleFactor(initialPlatforms.nNonZeroCountEdges);

    initialPlatforms.setGapBetweenConnections(spaceForGaps / initialPlatforms.nPlatforms || 1);
    initialPlatforms.setMiddleGap(0);

    const updatedPlatforms = updateRemainingPlatformData(
      _.cloneDeep(initialPlatforms),
      platformMaxWidth,
      sidesMaxWidth,
      channelWidthScale,
      platformType,
      platformMinWidth,
      platformWidthPaddingForBox,
      wallHeight,
      radius,
      xCenter
    );

    setPlatforms(updatedPlatforms);
  }, [initialPlatforms, platformType, radius, sidesMaxWidth, spaceForGaps, xCenter, yCenter]);
  return (
    <div>
      <h3>{crossingChartTitle}</h3>
      <div onMouseMove={updateCursorPosition} style={{ position: 'relative' }} ref={innerDiv}>
        {activePlatformDirection && activeFlow === 'both' && (
          <ChartTooltip
            position={cursorPosition}
            containerSize={innerDivSize}
            spaciousSide={spaciousSide}
          >
            {renderTooltip()}
          </ChartTooltip>
        )}

        <svg
          style={{ display: 'block' }}
          preserveAspectRatio="xMinYMin meet"
          xmlns="http://www.w3.org/2000/svg"
          width="100%"
          viewBox={`0 0 ${width} ${height}`}
        >
          <g>
            {platforms &&
              platforms.platformList.map((platform: ChartPlatformData, index: number) => {
                // For easier access across different faces
                const movementMap = {};
                platform.movement.frontOut.forEach((movement) => {
                  const incomingPlatform = platforms.platforms[movement.direction];
                  movementMap[movement.name] = {
                    platform: incomingPlatform,
                    movement: incomingPlatform.movement.frontIn.find(
                      (m) => m.name === platform.name
                    ),
                  };
                });
                if (platform.movement.rightOut) {
                  const movement = platform.movement.rightOut;
                  const incomingPlatform = platforms.platforms[movement.direction];
                  movementMap[movement.name] = {
                    platform: incomingPlatform,
                    movement: incomingPlatform.movement.leftIn,
                  };
                }
                if (platform.movement.leftOut) {
                  const movement = platform.movement.leftOut;
                  const incomingPlatform = platforms.platforms[movement.direction];
                  movementMap[movement.name] = {
                    platform: incomingPlatform,
                    movement: incomingPlatform.movement.rightIn,
                  };
                }

                return (
                  <Fragment key={index}>
                    <Platform
                      platform={platform}
                      type={platformType}
                      boxHeight={wallHeight}
                      yBase={yBase}
                      yMiddle={yMiddle}
                      onHover={(direction?: Direction) => activatePlatform(direction, 'both')}
                      isActive={
                        activeFlow === 'both' && activePlatformDirection === platform.direction
                      }
                      noCurve={true}
                    />

                    {platform.movement.frontOut
                      .concat([platform.movement.leftOut, platform.movement.rightOut])
                      .map((outgoingMovement, innerIndex) => {
                        if (!outgoingMovement) return;
                        // if (outgoingMovement.direction !== 'NE' || platform.direction !== 'E')
                        //   return;

                        let angleFrom = platform.connectionAngle;
                        const incomingInfo = movementMap[outgoingMovement.name];
                        let angleTo = incomingInfo.platform.connectionAngle;

                        const surfaceCoordinates = getEdgeCoordinates(
                          outgoingMovement,
                          platform,
                          incomingInfo.movement,
                          incomingInfo.platform,
                          angleFrom,
                          angleTo
                        );
                        return (
                          <TrafficFlow
                            key={innerIndex}
                            movement={outgoingMovement}
                            coordinates={surfaceCoordinates}
                            fromDirection={platform.direction}
                            angleFrom={angleFrom}
                            angleTo={angleTo}
                            color={platform.color}
                            noCurve={true}
                            activeState={getEdgeActiveState(
                              platform.direction,
                              outgoingMovement.direction
                            )}
                            onHover={(direction?: Direction) => activatePlatform(direction, 'in')}
                            translateFunction={translateFunction}
                          />
                        );
                      })}
                  </Fragment>
                );
              })}
          </g>
        </svg>
      </div>
    </div>
  );
};

export default CrossingChartV2;
