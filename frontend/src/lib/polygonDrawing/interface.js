import CountingAreaLoader from './extendedCountingAreaLoader';
import type { CountingAreas, Line } from './typedefs';

const getCountingAreas = (lines: Line[], width: number, height: number): CountingAreas => {
  return new CountingAreaLoader().calculateCountingAreas(lines, width, height);
};

export default getCountingAreas;
