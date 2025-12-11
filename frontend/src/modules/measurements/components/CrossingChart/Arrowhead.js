//@flow
import React from 'react';
import './styles.css';

type Props = {
  radius: number,
  widths: { in: number, out: number },
  isActive: boolean,
};

const Arrowhead = (props: Props) => {
  const { widths, radius, isActive } = props;
  const pathArrowhead = `M101,${100 - radius - 1} L${100 + widths.in},${100 - radius - 1} L${101 +
    widths.in * 0.5},${100 - radius - 4}  L101,${100 - radius - 1}Z`;

  return (
    <path
      d={pathArrowhead}
      className={`arrowhead${isActive ? ' arrowheadActive' : ''}`}
      strokeWidth="0"
    />
  );
};

export default Arrowhead;
