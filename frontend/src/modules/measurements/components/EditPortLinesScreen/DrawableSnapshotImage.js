//@flow
import React, { Fragment, useEffect, useReducer } from 'react';
import { Button, Popup } from 'semantic-ui-react';
import { T } from 'lib/lioness';
import omit from 'lodash/omit';
import SnapshotImage from './SnapshotImage';
import analysisTypes from './analysisTypes';
import type { Distance, PortLine } from 'modules/measurements/typedefs';
import type { RenderLineProps } from './util';
import { get_intersection_point } from './util';

type Props = RenderLineProps & {
  originalPortLines: PortLine[],
  onUpdatedPortLines: (PortLine[]) => void,
  distances: Distance[],
  originalDistance: Distance,
  onUpdatedDistance: Distance => void,
};

type State = {
  portLines: PortLine[],
  drawnLines: PortLine[],
  temporaryLine: PortLine,
  isDrawing: boolean,
  enableDrawing: boolean,
  enableDrag: boolean,
  onDrag: boolean,
  lastX: number,
  lastY: number,
  dragLines: Array,
  prevLine: PortLine,
  nextLine: PortLine,
  addLineMode: boolean,
};

const initialState = {
  portLines: [],
  drawnLines: [],
  temporaryLine: {},
  isDrawing: false,
  enableDrawing: false,
  enableDrag: true,
  onDrag: false,
  lastX: 0,
  lastY: 0,
  dragLines: [],
  prevLine: null,
  nextLine: null,
  addLineMode: false,
};

const drawLinesReducer = (state: State, action) => {
  switch (action.type) {
    case 'startLine':
      return { ...state, isDrawing: true, lastX: action.x, lastY: action.y };
    case 'drawLine':
      return {
        ...state,
        portLines: [...state.drawnLines, action.temporaryLine],
        temporaryLine: action.temporaryLine,
      };
    case 'finishLine':
      return {
        ...state,
        drawnLines: action.lines,
        portLines: action.lines,
        isDrawing: false,
        addLineMode: false,
        lastX: null,
        lastY: null,
        temporaryLine: null,
      };
    case 'startDrag':
      return { ...state, enableDrag: true, dragLines: [action.prevLine, action.nextLine] };
    case 'dragLines':
      return { ...state, onDrag: true };
    case 'stopDrag':
      return { ...state, enableDrag: false, onDrag: false, dragLines: [] };
    case 'disable':
      return { ...state, enableDrawing: false };
    case 'enable':
      return { ...state, enableDrawing: true };
    case 'clear':
      return { ...state, portLines: [], drawnLines: [], enableDrawing: true, enableDrag: false };
    case 'reset':
      return {
        ...initialState,
        portLines: action.originalPortLines,
        drawnLines: action.originalPortLines,
      };
    case 'changeNames':
      return {
        ...state,
        portLines: state.portLines.map(({ name, ...rest }, i) => ({
          name: action.names[i],
          ...rest,
        })),
      };
    case 'enableAddLines':
      return {
        ...state,
        addLineMode: true,
      };
    case 'disableAddLines':
      return {
        ...state,
        addLineMode: false,
      };
    case 'insertLine':
      return { ...state };
    default:
      throw new Error();
  }
};

function getDistance(xA, yA, xB, yB) {
  const xDiff: number = xA - xB;
  const yDiff: number = yA - yB;

  return Math.sqrt(xDiff * xDiff + yDiff * yDiff);
}

const DrawableSnapshotImage = (props: Props) => {
  const {
    width,
    height,
    analysisType,
    portLines,
    originalPortLines,
    onUpdatedPortLines,
    originalDistance,
    onUpdatedDistance,
  } = props;

  const initialDistanceLine =
    analysisType === 'speed'
      ? {
          ...originalDistance.line,
          name: 'Distance Line',
        }
      : {};
  const initialDistanceLineInformation =
    analysisType === 'speed'
      ? {
          fromPortLine: originalDistance.fromPortLine,
          toPortLine: originalDistance.toPortLine,
          distance: originalDistance.distance,
        }
      : {};

  const initialStateWithPortLines = {
    ...initialState,
    portLines: analysisType === 'traffic' ? portLines : [initialDistanceLine],
    drawnLines: analysisType === 'traffic' ? portLines : [initialDistanceLine],
  };
  const [state, dispatch] = useReducer<State>(drawLinesReducer, initialStateWithPortLines);

  useEffect(() => {
    analysisType === 'traffic' &&
      state.isDrawing &&
      dispatch({ type: 'changeNames', names: portLines.map(pl => pl.name) });
  }, [analysisType, portLines, state.isDrawing]);

  const createLine = (
    startX: number,
    startY: number,
    x: number,
    y: number,
    name: string
  ): PortLine[] => {
    const addLinesName = analysisTypes[analysisType]
      ? analysisTypes[analysisType].addLineNames
      : false;

    const relX = x / width;
    const relY = y / height;
    const relStartX = startX / width;
    const relStartY = startY / height;
    const lineName = addLinesName
      ? name
        ? name
        : String.fromCharCode(65 + state.drawnLines.length)
      : '';

    return {
      name: lineName,
      x1: relStartX,
      y1: relStartY,
      x2: relX,
      y2: relY,
      absoluteCoordinates: {
        x1: startX,
        y1: startY,
        x2: x,
        y2: y,
      },
    };
  };

  const updatePortLines = (lines: PortLine[]) => {
    onUpdatedPortLines(lines.map(line => omit(line, ['absoluteCoordinates'])));
  };
  const updateDistanceLines = distanceLines => {
    const distanceLine = distanceLines.length
      ? {
          line: omit(distanceLines[0], ['absoluteCoordinates', 'name']),
          ...initialDistanceLineInformation,
        }
      : {};
    onUpdatedDistance(distanceLine);
  };
  const updateLines = lines => {
    analysisType === 'speed'
      ? updateDistanceLines(lines)
      : analysisType === 'traffic' && updatePortLines(lines);
  };
  const clearLines = e => {
    dispatch({ type: 'clear' });
    updateLines([]);
    e.preventDefault();
  };

  const resetToInitialState = e => {
    dispatch({
      type: 'reset',
      originalPortLines: analysisType === 'speed' ? [initialDistanceLine] : originalPortLines,
    });

    analysisType === 'speed'
      ? updateDistanceLines([initialDistanceLine])
      : updatePortLines(originalPortLines);
    e.preventDefault();
  };

  const toggleAddLineMode = e => {
    state.addLineMode
      ? dispatch({ type: 'disableAddLines' })
      : state.portLines.length < analysisTypes[analysisType]?.linesCount &&
        dispatch({ type: 'enableAddLines' });
    e.preventDefault();
  };

  const getActionPos = event => {
    let posX, posY;

    if (event.nativeEvent.type === 'touchstart' || event.nativeEvent.type === 'touchmove') {
      const { touches, target } = event;
      const targetProps = target.getBoundingClientRect();
      posX = touches[0].clientX - targetProps.x;
      posY = touches[0].clientY - targetProps.y;
    } else if (event.nativeEvent.type === 'touchend') {
      const { target } = event;
      const targetProps = target.getBoundingClientRect();
      posX = event.nativeEvent.changedTouches[0].pageX - targetProps.x;
      posY = event.nativeEvent.changedTouches[0].pageY - targetProps.y;
    } else {
      posX = event.nativeEvent.offsetX;
      posY = event.nativeEvent.offsetY;
    }

    return [posX, posY];
  };

  const startAction = (event: SyntheticEvent<HTMLCanvasElement>) => {
    const [posX, posY] = getActionPos(event);

    if (event.nativeEvent.which === 3) {
      event.nativeEvent.preventDefault();
      event.nativeEvent.stopImmediatePropagation();
      return false;
    }

    if (!state.enableDrawing) {
      let prevLine, nextLine;
      if (!state.addLineMode) {
        for (const line of state.portLines) {
          const distStart = getDistance(
            line.absoluteCoordinates.x1,
            line.absoluteCoordinates.y1,
            posX,
            posY
          );

          const distEnd = getDistance(
            line.absoluteCoordinates.x2,
            line.absoluteCoordinates.y2,
            posX,
            posY
          );

          if (analysisType === 'speed' && distStart < 10) {
            prevLine = null;
            nextLine = line;
          } else if (analysisType === 'speed' && distEnd < 10) {
            prevLine = line;
            nextLine = null;
          } else if (distStart < 10) {
            nextLine = line;
            const index = state.portLines.indexOf(line);
            prevLine = index
              ? state.portLines[index - 1]
              : state.portLines[state.portLines.length - 1];
          }
        }
        dispatch({ type: 'startDrag', prevLine, nextLine });
      } else {
        // try for all combinations to find the right previous and next lines
        for (let iIndex = 0; iIndex < state.portLines.length; iIndex++) {
          const originalLine = state.portLines[iIndex];
          const nextOriginalLine =
            iIndex + 1 >= state.portLines.length ? state.portLines[0] : state.portLines[iIndex + 1];

          // Previous line modification
          const previousLine = createLine(
            originalLine.absoluteCoordinates.x1,
            originalLine.absoluteCoordinates.y1,
            posX,
            posY,
            originalLine.name
          );

          // New line (center point)
          const centerLine = createLine(
            posX,
            posY,
            nextOriginalLine.absoluteCoordinates.x1,
            nextOriginalLine.absoluteCoordinates.y1
          );

          // state.portlines but with modified previous line
          let newLines = [];

          // eslint-disable-next-line array-callback-return
          state.portLines.map(line => {
            if (line.name === previousLine.name) {
              newLines.push({
                ...previousLine,
                directionName: line.directionName,
                changed: true,
              });
            } else {
              newLines.push(line);
            }
          });

          // Check intersects
          let foundIntersect = false;
          for (let jIndex = 0; jIndex < newLines.length; jIndex++) {
            const newLine = state.portLines[jIndex];
            let intersection_point = get_intersection_point(
              newLine.absoluteCoordinates.x1,
              newLine.absoluteCoordinates.y1,
              newLine.absoluteCoordinates.x2,
              newLine.absoluteCoordinates.y2,
              previousLine.absoluteCoordinates.x1,
              previousLine.absoluteCoordinates.y1,
              previousLine.absoluteCoordinates.x2,
              previousLine.absoluteCoordinates.y2
            );
            if (intersection_point) {
              if (
                !(
                  (intersection_point.x.toPrecision(6) ===
                    newLine.absoluteCoordinates.x1.toPrecision(6) &&
                    intersection_point.y.toPrecision(6) ===
                      newLine.absoluteCoordinates.y1.toPrecision(6)) ||
                  (intersection_point.x.toPrecision(6) ===
                    newLine.absoluteCoordinates.x2.toPrecision(6) &&
                    intersection_point.y.toPrecision(6) ===
                      newLine.absoluteCoordinates.y2.toPrecision(6))
                )
              ) {
                // console.log({
                //   line1: newLine,
                //   line2: previousLine.name,
                //   data: intersection_point,
                // });
                // console.log('Found intersect in previous line, breaking.');
                foundIntersect = true;
                break;
              }
            }
            intersection_point = get_intersection_point(
              newLine.absoluteCoordinates.x1,
              newLine.absoluteCoordinates.y1,
              newLine.absoluteCoordinates.x2,
              newLine.absoluteCoordinates.y2,
              centerLine.absoluteCoordinates.x1,
              centerLine.absoluteCoordinates.y1,
              centerLine.absoluteCoordinates.x2,
              centerLine.absoluteCoordinates.y2
            );
            if (intersection_point) {
              if (
                !(
                  (intersection_point.x.toPrecision(6) ===
                    newLine.absoluteCoordinates.x1.toPrecision(6) &&
                    intersection_point.y.toPrecision(6) ===
                      newLine.absoluteCoordinates.y1.toPrecision(6)) ||
                  (intersection_point.x.toPrecision(6) ===
                    newLine.absoluteCoordinates.x2.toPrecision(6) &&
                    intersection_point.y.toPrecision(6) ===
                      newLine.absoluteCoordinates.y2.toPrecision(6))
                )
              ) {
                // console.log({
                //   line1: newLine,
                //   line2: centerLine.name,
                //   data: intersection_point,
                // });
                // console.log('Found intersect in new line, breaking.');
                foundIntersect = true;
                break;
              }
            }
          }
          if (foundIntersect) continue;

          // No intersects at this point
          let finalLines = [];

          // eslint-disable-next-line array-callback-return
          newLines.map(line => {
            if (line.name === previousLine.name) {
              finalLines.push(previousLine);
              finalLines.push(centerLine);
            } else {
              finalLines.push(line);
            }
          });
          dispatch({ type: 'finishLine', lines: finalLines });
          updatePortLines(finalLines);
          return;
        }
        return;
      }
      return;
    }

    if (
      analysisType === 'speed' &&
      portLines.length >= parseInt(analysisTypes[analysisType]?.linesCount)
    ) {
      dispatch({ type: 'disable' });
      return;
    } else if (
      analysisType === 'traffic' &&
      portLines.length >= parseInt(analysisTypes[analysisType]?.linesCount) - 1
    ) {
      dispatch({ type: 'disable' });
      return;
    }

    if (!state.isDrawing) {
      dispatch({ type: 'startLine', x: posX, y: posY });

      const temporaryLine = createLine(posX, posY, posX, posY);
      dispatch({ type: 'drawLine', temporaryLine });
    } else {
      if (state.drawnLines.length >= 2) {
        const dist = getDistance(
          state.drawnLines[0].absoluteCoordinates.x1,
          state.drawnLines[0].absoluteCoordinates.y1,
          posX,
          posY
        );

        if (dist < 10) {
          const lines = [
            ...state.drawnLines,
            createLine(
              state.lastX,
              state.lastY,
              state.drawnLines[0].absoluteCoordinates.x1,
              state.drawnLines[0].absoluteCoordinates.y1
            ),
          ];

          dispatch({ type: 'finishLine', lines });
          dispatch({ type: 'disable' });
          return;
        }
      }

      if (event.nativeEvent.type !== 'touchstart') {
        if (
          analysisType === 'traffic' &&
          state.drawnLines.length >= analysisTypes[analysisType].linesCount - 2
        ) {
          const lines = [
            ...state.drawnLines,
            createLine(state.lastX, state.lastY, posX, posY),
            createLine(
              posX,
              posY,
              state.drawnLines[0].absoluteCoordinates.x1,
              state.drawnLines[0].absoluteCoordinates.y1,
              String.fromCharCode(65 + state.drawnLines.length + 1)
            ),
          ];

          dispatch({ type: 'finishLine', lines });
          dispatch({ type: 'disable' });
        } else {
          const lines = [...state.drawnLines, createLine(state.lastX, state.lastY, posX, posY)];

          dispatch({ type: 'finishLine', lines });
          if (analysisType === 'speed') {
            dispatch({ type: 'disable' });
          } else {
            dispatch({ type: 'startLine', x: posX, y: posY });

            const temporaryLine = createLine(
              posX,
              posY,
              posX,
              posY,
              String.fromCharCode(65 + state.drawnLines.length + 1)
            );

            dispatch({ type: 'drawLine', temporaryLine });
          }
        }
      }
    }
  };

  const moveAction = (event: SyntheticEvent<HTMLCanvasElement>) => {
    const [posX, posY] = getActionPos(event);

    if (!state.enableDrawing && state.enableDrag) {
      if (state.dragLines[0] && state.dragLines[1]) {
        state.dragLines[0].absoluteCoordinates.x2 = posX;
        state.dragLines[0].absoluteCoordinates.y2 = posY;
        state.dragLines[1].absoluteCoordinates.x1 = posX;
        state.dragLines[1].absoluteCoordinates.y1 = posY;

        state.dragLines[0].x2 = posX / event.nativeEvent.target.width;
        state.dragLines[0].y2 = posY / event.nativeEvent.target.height;
        state.dragLines[1].x1 = posX / event.nativeEvent.target.width;
        state.dragLines[1].y1 = posY / event.nativeEvent.target.height;
      } else if (state.dragLines[0]) {
        state.dragLines[0].absoluteCoordinates.x2 = posX;
        state.dragLines[0].absoluteCoordinates.y2 = posY;
        state.dragLines[0].x2 = posX / event.nativeEvent.target.width;
        state.dragLines[0].y2 = posY / event.nativeEvent.target.height;
      } else if (state.dragLines[1]) {
        state.dragLines[1].absoluteCoordinates.x1 = posX;
        state.dragLines[1].absoluteCoordinates.y1 = posY;
        state.dragLines[1].x1 = posX / event.nativeEvent.target.width;
        state.dragLines[1].y1 = posY / event.nativeEvent.target.height;
      }

      if (state.dragLines[0] || state.dragLines[1]) {
        dispatch({ type: 'dragLines' });
      }
    }

    if (state.isDrawing) {
      const temporaryLine = createLine(state.lastX, state.lastY, posX, posY);
      dispatch({ type: 'drawLine', temporaryLine });
    }
  };

  const endAction = (event: SyntheticEvent<HTMLCanvasElement>) => {
    const [posX, posY] = getActionPos(event);

    if (event.nativeEvent.type === 'touchend') {
      if (state.enableDrawing) {
        if (analysisType === 'traffic' && state.drawnLines.length >= 2) {
          const dist = getDistance(
            state.drawnLines[0].absoluteCoordinates.x1,
            state.drawnLines[0].absoluteCoordinates.y1,
            posX,
            posY
          );
          if (dist < 10) {
            const lines = [
              ...state.drawnLines,
              createLine(
                state.lastX,
                state.lastY,
                state.drawnLines[0].absoluteCoordinates.x1,
                state.drawnLines[0].absoluteCoordinates.y1
              ),
            ];

            dispatch({ type: 'finishLine', lines });
            updateLines(lines);
            dispatch({ type: 'disable' });
            return;
          }
        }

        if (state.drawnLines.length >= analysisTypes[analysisType].linesCount - 2) {
          const lines = [
            ...state.drawnLines,
            createLine(state.lastX, state.lastY, posX, posY),
            createLine(
              posX,
              posY,
              state.drawnLines[0].absoluteCoordinates.x1,
              state.drawnLines[0].absoluteCoordinates.y1,
              String.fromCharCode(65 + state.drawnLines.length + 1)
            ),
          ];

          dispatch({ type: 'finishLine', lines });
          updateLines(lines);
          dispatch({ type: 'disable' });
        } else {
          const lines = [...state.drawnLines, createLine(state.lastX, state.lastY, posX, posY)];

          dispatch({ type: 'finishLine', lines });
          dispatch({ type: 'startLine', x: posX, y: posY });
        }
      }
    } else {
      if (!state.enableDrawing) {
        dispatch({ type: 'stopDrag' });
        const lines = [...state.portLines];
        dispatch({ type: 'finishLine', lines });
        updateLines(lines);
      }
    }
  };
  const onTouchStart = (event: SyntheticEvent<HTMLCanvasElement>) => {
    startAction(event);
  };
  const onTouchMove = (event: SyntheticEvent<HTMLCanvasElement>) => {
    moveAction(event);
  };
  const onTouchEnd = (event: SyntheticEvent<HTMLCanvasElement>) => {
    endAction(event);
  };

  const onMouseDown = (event: SyntheticEvent<HTMLCanvasElement>) => {
    startAction(event);
  };
  const onMouseMove = (event: SyntheticEvent<HTMLCanvasElement>) => {
    moveAction(event);
  };
  const onMouseUp = (event: SyntheticEvent<HTMLCanvasElement>) => {
    endAction(event);
  };

  return (
    <Fragment>
      <div>
        <SnapshotImage
          {...props}
          portLines={state.portLines}
          extraLines={portLines}
          onMouseDown={onMouseDown}
          onMouseMove={onMouseMove}
          onMouseUp={onMouseUp}
          onTouchStart={onTouchStart}
          onTouchMove={onTouchMove}
          onTouchEnd={onTouchEnd}
          analysisType={analysisType}
          isDrawing={state.isDrawing}
        />
      </div>
      <div style={{ width, paddingTop: '10px', paddingRight: '5px', margin: 'auto' }}>
        <Popup
          content={<T>Clear all lines.</T>}
          trigger={
            <Button
              floated="right"
              circular
              color="red"
              icon="trash alternate"
              onClick={clearLines}
            />
          }
        />
        {!!portLines && (
          <Popup
            content={<T>Reset to initial state.</T>}
            trigger={
              <Button
                floated="right"
                circular
                color="blue"
                icon="undo alternate"
                onClick={resetToInitialState}
              />
            }
          />
        )}
        {analysisType === 'traffic' && !state.isDrawing && state.portLines.length > 0 && (
          <Popup
            content={
              state.portLines.length < analysisTypes[analysisType]?.linesCount ? (
                <T>Add Line</T>
              ) : (
                <T>Max Lines Drawn</T>
              )
            }
            trigger={
              <Button
                floated="right"
                circular
                color={state.addLineMode ? 'green' : 'grey'}
                icon="plus circle"
                onClick={toggleAddLineMode}
              />
            }
          />
        )}
      </div>
    </Fragment>
  );
};

export default DrawableSnapshotImage;
