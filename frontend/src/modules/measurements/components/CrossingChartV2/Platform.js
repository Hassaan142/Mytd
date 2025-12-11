import { useTranslators } from 'lib/lioness';
import type {
  ChartPlatformData,
  MovementData,
} from 'modules/measurements/components/CrossingChartV2/typedefs';
import { PlatformType } from 'modules/measurements/components/CrossingChartV2/typedefs';
import { PATH_AMOUNT_FONT_SIZE } from 'modules/measurements/components/CrossingChartV2/utils';
import { useMemo } from 'react';

type Props = {
  platform: ChartPlatformData,
  yBase: number,
  yMiddle: number,
  onHover?: Function,
  type?: PlatformType,
  boxHeight?: number,
  isActive?: boolean,
  noCurve?: boolean,
};

const Platform = (props: Props) => {
  const {
    platform,
    type = 'line',
    boxHeight = 20,
    yBase,
    yMiddle,
    onHover,
    isActive = false,
    noCurve = false,
  } = props;
  const { t } = useTranslators();

  const inOutTextOffset = useMemo(() => (type === 'box' ? 20 : 16), [type]);
  const directionTextOffset = useMemo(() => (type === 'box' ? 25 : 24), [type]);

  const angle: number = useMemo(() => platform.angle, [platform.angle]);

  const totalIncoming = useMemo(() => platform.movement.totalIn, [platform?.movement.totalIn]);
  const totalOutgoing = useMemo(() => platform.movement.totalOut, [platform?.movement.totalOut]);

  const outgoingWidth = useMemo(() => platform.outgoingWidth, [platform]);
  const incomingWidth = useMemo(() => platform.incomingWidth, [platform]);
  const gapBetweenConnections = useMemo(() => platform.gapBetweenConnections, [platform]);

  const xLeft = useMemo(() => platform.xLeft, [platform]);
  const xRight = useMemo(() => platform.xRight, [platform]);

  const textNeedsRotation = useMemo(() => angle > 90 && angle < 270, [angle]);
  const directionLabel = useMemo(() => t(platform.direction), [platform.direction, t]);
  const mainDividerPath = useMemo(() => {
    const parts = ['M'];

    if (type === 'box') {
      parts.push(100 - outgoingWidth, yBase - boxHeight);
      parts.push(100 - outgoingWidth, yBase);
      parts.push(100 + incomingWidth, yBase);
      parts.push(100 + incomingWidth, yBase - boxHeight);
    } else {
      parts.push(100 - outgoingWidth, yBase, 100 + incomingWidth, yBase);
    }

    return parts.join(' ');
  }, [boxHeight, incomingWidth, outgoingWidth, type, yBase]);

  const flowDividerProps = {
    stroke: 'grey',
    strokeOpacity: '.5',
    strokeWidth: '.5',
  };

  const getPathAmountText = (index: number, movement: MovementData) => {
    const {
      pathAmountText: { x, yOffset },
      count,
    } = movement;
    let y = yBase - yOffset;
    let rotationDegrees;
    if (movement.side === 'front') {
      rotationDegrees = ['W', 'SW', 'NW'].includes(platform.direction) ? 90 : -90;
    } else {
      rotationDegrees = ['SW', 'S', 'SE'].includes(platform.direction) ? 180 : 0;
    }

    return (
      <text
        key={index}
        x={x}
        y={y}
        textAnchor="middle"
        dominantBaseline="central"
        fontFamily="Verdana"
        fontSize={PATH_AMOUNT_FONT_SIZE}
        transform={`rotate(${rotationDegrees} ${x} ${y})`}
      >
        {count}
      </text>
    );
  };

  const getArrowheads = () => {
    let width = platform.baseIncomingWidth < 4 ? 4 : platform.baseIncomingWidth;
    let x = 100;
    let y = yBase - 1;

    const arrowHeadProps = {
      className: `arrowhead${isActive ? ' arrowheadActive' : ''}`,
      strokeWidth: '0',
      stroke: 'red',
    };

    let arrows = [];
    if (platform.movement.frontIn.length) {
      const frontFacingArrowParts = [
        'M',
        x + gapBetweenConnections,
        y,
        'L',
        x + width,
        y,
        x + gapBetweenConnections / 2 + width / 2,
        y - 3,
        'L',
        x + gapBetweenConnections,
        y,
        'Z',
      ];
      arrows.push(<path key={'main'} d={frontFacingArrowParts.join(' ')} {...arrowHeadProps} />);
    }

    if (platform.movement.leftIn) {
      x = xLeft + 1;
      width = platform.movement.leftIn.width;
      const leftFacingArrowParts = [
        'M',
        x,
        yMiddle + gapBetweenConnections,
        'L',
        x,
        yMiddle + width,
        'L',
        x + 3,
        yMiddle + gapBetweenConnections / 2 + width / 2,
        'L',
        x,
        yMiddle + gapBetweenConnections,
        'Z',
      ];
      arrows.push(<path key={'leftIn'} d={leftFacingArrowParts.join(' ')} {...arrowHeadProps} />);
    }

    if (platform.movement.rightIn) {
      x = xRight - 1;
      width = platform.movement.rightIn.width;
      const rightFacingArrowParts = [
        'M',
        x,
        yMiddle - gapBetweenConnections,
        'L',
        x,
        yMiddle - width,
        'L',
        x - 3,
        yMiddle - gapBetweenConnections / 2 - width / 2,
        'L',
        x,
        yMiddle - gapBetweenConnections,
        'Z',
      ];
      arrows.push(<path key={'rightIn'} d={rightFacingArrowParts.join(' ')} {...arrowHeadProps} />);
    }

    return <>{arrows.map((arrow) => arrow)}</>;
  };

  const getFlowDividers = () => {
    let dividers = [];

    if (platform.movement.frontIn?.length) {
      dividers.push(
        <path key={'front'} d={`M 100 ${yBase} V ${yBase + 3}`} {...flowDividerProps} />
      );
    }
    if (noCurve) {
      return;
    }
    if (platform.movement.leftOut || platform.movement.leftIn) {
      dividers.push(
        <path key={'left'} d={`M ${xLeft} ${yMiddle} H ${xLeft - 3}`} {...flowDividerProps} />
      );
    }
    if (platform.movement.rightOut || platform.movement.rightIn) {
      dividers.push(
        <path key={'right'} d={`M ${xRight} ${yMiddle} H ${xRight + 3}`} {...flowDividerProps} />
      );
    }
    return <>{dividers.map((divider) => divider)}</>;
  };

  return (
    <>
      <g
        transform={`rotate(${angle} 100 100)`}
        pointerEvents="none"
        style={{ pointerEvents: 'bounding-box' }}
        onMouseEnter={() => onHover(platform.direction)}
        onMouseLeave={() => onHover()}
      >
        {/** Total incoming / outgoing */}
        {totalOutgoing && (
          <text
            x={99}
            y={yBase - inOutTextOffset}
            textAnchor="middle"
            fontFamily="Verdana"
            fontSize="3"
            transform={textNeedsRotation ? `rotate(180 99 ${yBase - 1.5 - inOutTextOffset})` : ''}
          >
            {textNeedsRotation
              ? `${t('Out')}: ${totalOutgoing} - ${t('In')}: ${totalIncoming}`
              : `${t('In')}: ${totalIncoming} - ${t('Out')}: ${totalOutgoing}`}
          </text>
        )}
        {/** Direction label */}
        <text
          x={99}
          y={yBase - directionTextOffset}
          textAnchor="middle"
          fontFamily="Verdana"
          fontSize="7"
          fill="#AAA"
          cursor="pointer"
          transform={textNeedsRotation ? `rotate(180 99 ${yBase - 3 - directionTextOffset})` : ''}
        >
          {platform.name === directionLabel
            ? platform.name
            : `${platform.name} – ${directionLabel}`}
        </text>
        {/*/!** Arrow head *!/*/}
        {getArrowheads()}
        {/** Main Divider Line or Box */}
        <path
          d={mainDividerPath}
          stroke="black"
          strokeOpacity="0.5"
          strokeWidth="1"
          fill={'none'}
        />
        {/** Flow Dividers */}
        {getFlowDividers()}
        {/** Outgoing path amounts */}
        {platform.movement.frontOut.map((movement, index) => getPathAmountText(index, movement))}
        {/** In path amounts */}
        {platform.movement.frontIn.map((movement, index) => getPathAmountText(index, movement))}
        {/** Left outgoing path amounts */}
        {platform.movement.leftOut?.pathAmountText &&
          getPathAmountText('leftOut', platform.movement.leftOut)}
        {platform.movement.leftIn?.pathAmountText &&
          getPathAmountText('leftIn', platform.movement.leftIn)}
        {platform.movement.rightOut?.pathAmountText &&
          getPathAmountText('rightOut', platform.movement.rightOut)}
        {platform.movement.rightIn?.pathAmountText &&
          getPathAmountText('rightIn', platform.movement.rightIn)}
      </g>
    </>
  );
};

export default Platform;
