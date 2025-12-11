//@flow
export type Point = {
  x: number,
  y: number,
  rx: number,
  ry: number,
};

export type Line = {
  name: string,
  x: number,
  rx: number,
  y: number,
  ry: number,
  x1: number,
  rx1: number,
  y1: number,
  ry1: number,
  description: string,
  disabled: boolean,
  distance: number,
};

export type CountingArea = {
  name: string,
  points: Point[],
};

export type CountingAreas = {
  areas: CountingArea[],
};
