//@flow
import React from 'react';
import sortBy from 'lodash/sortBy';
import { useTranslators } from 'lib/lioness';
import * as util from './util';
import './styles.css';
import Arrowhead from './Arrowhead';
import type { EdgeTraffic, Direction, EdgeTrafficPath } from 'modules/measurements/typedefs';

type Props = {
  direction: Direction,
  directionName: string,
  angle: number,
  edgeData: EdgeTraffic,
  radius: number,
  isActive: boolean,
  incoming: number,
  outgoing: number,
  onHover: (edge: ?Direction) => void,
};

const getCleanedEdgeDataSortedByOffset = (edgeData: EdgeTrafficPath, direction: Direction) =>
  sortBy(Object.keys(edgeData), ['offset'])
    .filter(key => key !== direction && edgeData[key].amount !== null)
    .map(key => edgeData[key]);

const getPathAmountTextData = (
  edgeDataObjs: [],
  inOrOut: 'IN' | 'OUT',
  fontSizePathAmount: number,
  initPrevObj: * = null
) =>
  edgeDataObjs.map((obj, index, arr) => {
    const prevObj = index ? arr[index - 1] : initPrevObj;
    const xSign = inOrOut === 'IN' ? 1 : -1;
    const x = 100 + (obj.offset + obj.width / 2) * xSign;
    const prevX = prevObj ? 100 + (prevObj.offset + prevObj.width / 2) * xSign : 0;
    const yOffset = Math.abs(x - prevX) > fontSizePathAmount ? 0 : 4;
    return {
      amount: obj.amount,
      x: x,
      yOffset: yOffset,
    };
  });

const getPathAmountText = (
  key: string,
  x: number,
  yOffset: number,
  direction: Direction,
  amount: number,
  radius: number,
  fontSize: number
) => {
  const y = 100 - radius - 9 + yOffset;
  return (
    <text
      key={key}
      x={x}
      y={y}
      textAnchor="middle"
      dominantBaseline="central"
      fontFamily="Verdana"
      fontSize={fontSize}
      transform={`rotate(${['W', 'SW', 'NW'].includes(direction) ? 90 : -90} ${x} ${y})`}
    >
      {amount}
    </text>
  );
};

const getPathAmountTextInOut = (
  pathAmountTextDataArr: [],
  index: number,
  direction: Direction,
  radius: number,
  fontSize: number
) => {
  const { x, yOffset, amount } = pathAmountTextDataArr[index];
  const prevOffset = index ? pathAmountTextDataArr[index - 1].yOffset : 0;
  const yNewOffset = prevOffset && yOffset ? 2 : yOffset;
  return getPathAmountText(index, x, yNewOffset, direction, amount, radius, fontSize);
};

const Edge = (props: Props) => {
  const {
    direction,
    directionName,
    radius,
    angle,
    edgeData,
    isActive,
    incoming,
    outgoing,
    onHover,
  } = props;

  const { t } = useTranslators();
  const directionMapping = {
    N: t('N'),
    NE: t('NE'),
    E: t('E'),
    SE: t('SE'),
    S: t('S'),
    SW: t('SW'),
    W: t('W'),
    NW: t('NW'),
  };

  const translatedDirection = directionMapping[direction] || direction;
  const widths = util.getEdgeWidths(direction, edgeData);

  const textNeedsRotation = angle > 90 && angle < 270;
  const fontSizePathAmount = 2.5;
  const sortedDataIn = getCleanedEdgeDataSortedByOffset(
    edgeData[direction].in,
    direction
  ).reverse();
  const sortedDataOut = getCleanedEdgeDataSortedByOffset(edgeData[direction].out, direction);
  const pathAmountTextDataIn = getPathAmountTextData(sortedDataIn, 'IN', fontSizePathAmount);
  const pathAmountTextDataOut = getPathAmountTextData(
    sortedDataOut,
    'OUT',
    fontSizePathAmount
    // sortedDataIn[sortedDataIn.length - 1]
  );

  return (
    <g transform={`rotate(${angle} 100 100)`} pointerEvents="none">
      {/** Path amounts IN */}
      {pathAmountTextDataIn.map((data, index, arr) =>
        getPathAmountTextInOut(arr, index, direction, radius, fontSizePathAmount)
      )}
      {/** Path amounts OUT */}
      {pathAmountTextDataOut.map((data, index, arr) =>
        getPathAmountTextInOut(arr, index, direction, radius, fontSizePathAmount)
      )}
      {/** Dividing line */}
      <path
        d={`M ${100 - widths.out} ${100 - radius} H ${100 + widths.in}`}
        stroke="black"
        strokeOpacity="0.5"
        strokeWidth="1"
      />
      {/** Course divider */}
      <path
        d={`M 100 ${100 - radius} V ${100 - radius + 3}`}
        stroke="grey"
        strokeOpacity=".5"
        strokeWidth=".5"
      />
      {/** Path amounts above course divider (U-Turn -> IN=OUT) */}
      {edgeData[direction].in[direction] &&
        getPathAmountText(
          'turn',
          100,
          8.5 - edgeData[direction].in[direction].amount.toString().length,
          direction,
          edgeData[direction].in[direction].amount,
          radius,
          fontSizePathAmount
        )}

      {/** Arrow head */}
      <Arrowhead radius={radius} widths={widths} isActive={isActive} />

      {/** Direction label */}
      <text
        x="100"
        y={100 - radius - 24}
        textAnchor="middle"
        fontFamily="Verdana"
        fontSize="7"
        fill="#AAA"
        pointerEvents="all"
        onMouseOver={() => onHover(direction)}
        onFocus={() => onHover(direction)}
        onMouseOut={() => onHover()}
        onBlur={() => onHover()}
        className="edgeLabel"
        transform={textNeedsRotation ? `rotate(180 100 ${100 - radius - 26})` : ''}
      >
        {directionName === translatedDirection
          ? directionName
          : `${directionName} – ${translatedDirection}`}
      </text>

      {/** Total incoming / outgoing */}
      <text
        x={99}
        y={100 - radius - 16}
        textAnchor="middle"
        fontFamily="Verdana"
        fontSize="3"
        pointerEvents="none"
        transform={textNeedsRotation ? `rotate(180 99 ${100 - radius - 16})` : ''}
      >
        {textNeedsRotation
          ? `${t('Out')}: ${outgoing} - ${t('In')}: ${incoming}`
          : `${t('In')}: ${incoming} - ${t('Out')}: ${outgoing}`}
      </text>
    </g>
  );
};

export default Edge;
