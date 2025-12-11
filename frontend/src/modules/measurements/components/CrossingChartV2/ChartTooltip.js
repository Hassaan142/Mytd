//@flow
import React, { useMemo } from 'react';
import type { Point } from 'modules/measurements/typedefs';
import type { SpaciousSide } from 'modules/measurements/components/CrossingChartV2/typedefs';

type Props = {
  position: Point,
  containerSize: Point,
  spaciousSide?: SpaciousSide, // Tooltip will position towards the more spacious side
  children: React$Node,
};

const ChartTooltip = (props: Props) => {
  const { position, containerSize, spaciousSide = 'both', children } = props;
  const verticalSpacing = 15;
  const horizontalSpacing = 45;

  const verticalPosition = useMemo(
    () => (position[1] > containerSize[1] / 2 ? 'bottom' : 'top'),
    [containerSize, position]
  );
  const horizontalPosition = useMemo(
    () => (position[0] > containerSize[0] / 2 ? 'right' : 'left'),
    [containerSize, position]
  );

  const positionStyle = useMemo(() => {
    const style = {};

    if (verticalPosition === 'top') {
      style.bottom = verticalSpacing;
    } else {
      style.top = verticalSpacing;
    }

    if (spaciousSide === 'left') {
      style.right = horizontalSpacing;
    } else if (spaciousSide === 'ri' + '') {
      style.left = horizontalSpacing;
    } else {
      if (horizontalPosition === 'left') {
        style.right = horizontalSpacing;
      } else {
        style.left = horizontalSpacing;
      }
    }

    return style;
  }, [horizontalPosition, spaciousSide, verticalPosition]);
  return (
    <div
      style={{
        position: 'absolute',
        top: position[1] || 0,
        left: position[0] || 0,
        maxWidth: 200,
        width: 0,
        height: 0,
        borderBottom: '4px solid black',
        zIndex: 1000,
      }}
    >
      <div
        style={{
          position: 'absolute',
          height: 'auto',
          width: 'auto',
          background: 'white',
          ...positionStyle,
        }}
      >
        {children}
      </div>
    </div>
  );
};

export default ChartTooltip;
