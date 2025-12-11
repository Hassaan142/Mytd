//@flow
import React, { PureComponent, Fragment } from 'react';
import * as util from './util';
import type { Point, Direction } from 'modules/measurements/typedefs';
import './styles.css';

type Props = {
  from: Point,
  to: Point,
  fromDirection: Direction,
  toDirection: Direction,
  angleFrom: number,
  angleTo: number,
  translateFunction: ([number, number]) => [number, number],
  width: number,
  color: string,
  activeState: 'active' | 'inactive' | 'normal',
  onHover: (edge?: Direction) => void,
  onClick: () => void,
};

const getPathForStraight = (from: Point, to: Point, translateFunction: Function) => {
  return [
    'M',
    translateFunction(from)[0],
    translateFunction(from)[1],
    translateFunction(to)[0],
    translateFunction(to)[1],
  ].join(' ');
};

const getPathForUTurn = (from: Point, to: Point, translateFunction: Function) => {
  const bezierControlPointFrom = util.rotate(from, to, 270);
  const bezierControlPointTo = util.rotate(to, from, 90);
  return [
    'M',
    translateFunction(from)[0],
    translateFunction(from)[1],
    'C',
    translateFunction(bezierControlPointFrom)[0],
    translateFunction(bezierControlPointFrom)[1],
    translateFunction(bezierControlPointTo)[0],
    translateFunction(bezierControlPointTo)[1],
    translateFunction(to)[0],
    translateFunction(to)[1],
  ].join(' ');
};

const getPathForTurn = (
  from: Point,
  to: Point,
  angleFrom: number,
  angleTo: number,
  translateFunction: Function
) => {
  const [slopeFrom, interceptFrom] = util.getPerpendicularParams(from, angleFrom);
  const [slopeTo, interceptTo] = util.getPerpendicularParams(to, angleTo);
  const bezierControlPoint = util.lineIntersection(slopeFrom, interceptFrom, slopeTo, interceptTo);
  return [
    'M',
    translateFunction(from)[0],
    translateFunction(from)[1],
    'Q',
    translateFunction(bezierControlPoint)[0],
    translateFunction(bezierControlPoint)[1],
    translateFunction(to)[0],
    translateFunction(to)[1],
  ].join(' ');
};

class Connection extends PureComponent<Props, State> {
  element = null;

  static defaultProps = {
    activeState: 'none',
  };

  onMouseOver = () => {
    this.props.onHover(this.props.toDirection);
  };

  onMouseOut = () => this.props.onHover();

  getPath = () => {
    const { fromDirection, toDirection, from, to, angleFrom, angleTo, translateFunction } =
      this.props;

    if (fromDirection === toDirection) {
      return getPathForUTurn(from, to, translateFunction);
    }
    if (angleFrom % 180 === angleTo % 180) {
      return getPathForStraight(from, to, translateFunction);
    }
    return getPathForTurn(from, to, angleFrom, angleTo, translateFunction);
  };

  render() {
    const { fromDirection, toDirection, color, width, activeState, onClick } = this.props;
    const path = this.getPath();
    return (
      <Fragment>
        <path
          className={`path ${activeState}`}
          ref={(element) => (this.element = element)}
          onMouseOver={this.onMouseOver}
          onFocus={this.onMouseOver}
          onMouseOut={this.onMouseOut}
          onBlur={this.onMouseOut}
          onClick={onClick}
          data-from={fromDirection}
          data-to={toDirection}
          d={path}
          fill="transparent"
          pointerEvents="stroke"
          stroke={color}
          strokeWidth={width}
        />

        {activeState !== 'inactive' && (
          <path
            className={`path ${activeState === 'active' ? ' animating' : ''}`}
            onMouseOver={this.onMouseOver}
            onFocus={this.onMouseOver}
            onMouseOut={this.onMouseOut}
            onBlur={this.onMouseOut}
            onClick={onClick}
            pointerEvents="stroke"
            d={path}
            fill="transparent"
            stroke={color}
            strokeWidth={width / 2}
          />
        )}
      </Fragment>
    );
  }
}

export default Connection;
