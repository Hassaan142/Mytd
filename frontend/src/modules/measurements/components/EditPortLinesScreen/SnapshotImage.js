//@flow
import React, { useRef, useEffect, useState } from 'react';
import { Dimmer, Loader } from 'semantic-ui-react';
import { canvasRenderLines, type RenderLineProps } from './util';
import { Container } from './Styled';

type Props = RenderLineProps & {
  onTouchStart: (SyntheticEvent<HTMLCanvasElement>) => void,
  onTouchEnd: (SyntheticEvent<HTMLCanvasElement>) => void,
  onTouchMove: (SyntheticEvent<HTMLCanvasElement>) => void,
  onMouseDown: (SyntheticEvent<HTMLCanvasElement>) => void,
  onMouseMove: (SyntheticEvent<HTMLCanvasElement>) => void,
  onMouseUp: (SyntheticEvent<HTMLCanvasElement>) => void,
  analysisType: string,
  isDrawing: boolean,
};

const useCanvas = (onDraw: (ref: *) => void) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    onDraw(canvasRef.current);
  });
  return canvasRef;
};

const SnapshotImage = (props: Props) => {
  const { width, height } = props;
  const [loading, setLoading] = useState(true);
  const canvasRef = useCanvas(ref => {
    canvasRenderLines(ref.getContext('2d'), width, height, props, () => {
      setLoading(false);
    });
  });

  return (
    <Container style={{ width, height }}>
      {loading && (
        <Dimmer inverted active={true}>
          <Loader />
        </Dimmer>
      )}
      <canvas
        style={{ touchAction: 'none' }}
        width={width}
        height={height}
        onTouchStart={props.onTouchStart}
        onTouchEnd={props.onTouchEnd}
        onTouchMove={props.onTouchMove}
        onMouseDown={props.onMouseDown}
        onMouseMove={props.onMouseMove}
        onMouseUp={props.onMouseUp}
        onContextMenu={e => e.preventDefault()}
        ref={canvasRef}
      />
    </Container>
  );
};

export default SnapshotImage;
