import type { Direction, Point } from 'modules/measurements/typedefs';
import { Fragment, useCallback, useEffect, useMemo, useState } from 'react';
import * as util from 'modules/measurements/components/CrossingChart/util';
import type {
  MovementData,
  SurfaceCoordinates,
} from 'modules/measurements/components/CrossingChartV2/typedefs';
import { TrafficFlowActiveState } from 'modules/measurements/components/CrossingChartV2/typedefs';
import { areDirectionsOpposite } from 'modules/measurements/components/CrossingChartV2/utils';

type Props = {
  movement: MovementData,
  coordinates: SurfaceCoordinates,
  fromDirection: Direction,
  angleFrom: number,
  angleTo: number,
  color: string,
  noCurve?: boolean,
  onHover: Function,
  translateFunction: (Point) => Point,
  activeState: TrafficFlowActiveState,
};
const TrafficFlow = (props: Props) => {
  const {
    movement,
    fromDirection,
    angleFrom,
    angleTo,
    coordinates,
    color,
    onHover,
    translateFunction,
    activeState = 'normal',
    noCurve = false,
  } = props;
  const [mainPath, setMainPath] = useState('');
  const [dashAnimationPath, setDashAnimationPath] = useState('');
  const toDirection = useMemo(() => movement.direction, [movement.direction]);
  const directionsAreOpposite: boolean = useMemo(
    () => areDirectionsOpposite(fromDirection, toDirection),
    [fromDirection, toDirection]
  );
  const fill = useMemo(
    () => (noCurve && !directionsAreOpposite ? color : 'transparent'),
    [color, directionsAreOpposite, noCurve]
  );
  const strokeWidth = useMemo(
    () => (noCurve && !directionsAreOpposite ? 0 : movement.width),
    [directionsAreOpposite, movement.width, noCurve]
  );

  const getPathForStraight = (
    coordinates: SurfaceCoordinates,
    translateFunction: (Point) => Point
  ) => {
    const from = coordinates.middleConnectionPoints[0];
    const to = coordinates.middleConnectionPoints[1];
    const fromTranslated: Point = translateFunction(from);
    const toTranslated: Point = translateFunction(to);
    const path = ['M', ...fromTranslated, ...toTranslated].join(' ');
    return [path, path];
  };

  const getPathForUTurn = (coordinates: SurfaceCoordinates, translateFunction: Function) => {
    const from = coordinates.middleConnectionPoints[0];
    const to = coordinates.middleConnectionPoints[1];
    const bezierControlPointFrom = translateFunction(util.rotate(from, to, 270));
    const bezierControlPointTo = translateFunction(util.rotate(to, from, 90));
    const translatedFrom = translateFunction(from);
    const translatedTo = translateFunction(to);
    const path = [
      'M',
      translatedFrom[0],
      translatedFrom[1],
      'C',
      bezierControlPointFrom[0],
      bezierControlPointFrom[1],
      bezierControlPointTo[0],
      bezierControlPointTo[1],
      translatedTo[0],
      translatedTo[1],
    ].join(' ');
    return [path, path];
  };

  const getPathForTurn = (
    coordinates: SurfaceCoordinates,
    angleFrom: number,
    angleTo: number,
    translateFunction: Function
  ) => {
    if (!noCurve) {
      const from = coordinates.middleConnectionPoints[0];
      const to = coordinates.middleConnectionPoints[1];
      const translatedFrom = translateFunction(from);
      const translatedTo = translateFunction(to);
      const [slopeFrom, interceptFrom] = util.getPerpendicularParams(from, angleFrom);
      const [slopeTo, interceptTo] = util.getPerpendicularParams(to, angleTo);
      const bezierControlPoint = translateFunction(
        util.lineIntersection(slopeFrom, interceptFrom, slopeTo, interceptTo)
      );
      const path = [
        'M',
        translatedFrom[0],
        translatedFrom[1],
        'Q',
        bezierControlPoint[0],
        bezierControlPoint[1],
        translatedTo[0],
        translatedTo[1],
      ].join(' ');
      return [path, path];
    } else {
      const points = [];
      coordinates.polygonPoints.forEach((point) => {
        const translatedPoint = translateFunction(point);
        points.push(translatedPoint[0]);
        points.push(translatedPoint[1]);
      });
      const mainPath = ['M', ...points].join(' ');
      let animationPath = null;
      // console.log(coordinates);
      if (coordinates.dashAnimatingPoints?.length) {
        const pathParts = ['M'];
        coordinates.dashAnimatingPoints.forEach((point) => {
          const translatedPoint = translateFunction(point);
          pathParts.push(translatedPoint[0]);
          pathParts.push(translatedPoint[1]);
        });
        animationPath = pathParts.join(' ');
      }

      return [mainPath, animationPath];
    }
  };

  const onMouseOver = () => {
    onHover(toDirection);
  };
  const onMouseOut = () => {
    onHover();
  };

  const getMainPath = useCallback((): [string, string] => {
    if (fromDirection === toDirection) {
      return getPathForUTurn(coordinates, translateFunction);
    }
    if (angleFrom % 180 === angleTo % 180) {
      return getPathForStraight(coordinates, translateFunction);
    }

    return getPathForTurn(coordinates, angleFrom, angleTo, translateFunction);
  }, [angleFrom, angleTo, fromDirection, coordinates, toDirection, translateFunction]);

  useEffect(() => {
    const paths = getMainPath();
    setMainPath(paths[0]);
    setDashAnimationPath(paths[1]);
  }, [getMainPath, mainPath]);
  return (
    <Fragment>
      <path
        className={`path ${activeState}`}
        data-from={fromDirection}
        data-to={toDirection}
        d={mainPath}
        fill={fill}
        stroke={color}
        strokeWidth={strokeWidth}
        onMouseOver={onMouseOver}
        onFocus={onMouseOver}
        onMouseOut={onMouseOut}
        onBlur={onMouseOut}
      />
      {activeState !== 'inactive' && dashAnimationPath && (
        <path
          className={`path ${activeState} ${activeState === 'active' ? ' animating' : ''}`}
          d={dashAnimationPath}
          fill="transparent"
          stroke={color}
          strokeWidth={movement.width / 2}
          onMouseOver={onMouseOver}
          onFocus={onMouseOver}
          onMouseOut={onMouseOut}
          onBlur={onMouseOut}
        />
      )}
    </Fragment>
  );
};
export default TrafficFlow;
