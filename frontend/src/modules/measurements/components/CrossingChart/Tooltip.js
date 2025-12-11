import React, { useState, useEffect } from 'react';
import styled from 'styled-components';

const Container = styled.div`
  position: absolute;
  width: 200px;
  background-color: white;
  border: 1px solid black;
  padding: 8px;
  z-index: 1000;
  pointer-events: none;
  ${(props) => `
    left: ${props.$position.left}px;
    top: ${props.$position.top}px;
  `};
`;

const Tooltip = ({ edgeData, chartRef, onClose }) => {
  const [tooltipPosition, setTooltipPosition] = useState({ left: 0, top: 0 });

  useEffect(() => {
    const handleMouseMove = (event) => {
      if (chartRef?.current) {
        const chartRect = chartRef.current.getBoundingClientRect();


    const newPosition = {
          left: event.clientX - chartRect.left + 15,
          top: event.clientY - chartRect.top + 15,
        };

        newPosition.left = Math.max(10, Math.min(newPosition.left, chartRect.width - 210));
        newPosition.top = Math.max(10, Math.min(newPosition.top, chartRect.height - 60));

        setTooltipPosition(newPosition);
      }
    };

    const chartElement = chartRef?.current;
    if (chartElement) {
      chartElement.addEventListener('mousemove', handleMouseMove);
    }

    return () => {
      if (chartElement) {
        chartElement.removeEventListener('mousemove', handleMouseMove);
      }
    };
  }, [chartRef]);

  return (
    <Container $position={tooltipPosition}>
      {edgeData.in && Object.keys(edgeData.in).length > 0 && (
        <>
          <h4>Incoming</h4>
          <ul>
            {Object.keys(edgeData.in).map((key) => (
              <li key={key}>
                {key}: {edgeData.in[key].amount}
              </li>
            ))}
          </ul>
        </>
      )}
      {edgeData.out && Object.keys(edgeData.out).length > 0 && (
        <>
          <h4>Outgoing</h4>
          <ul>
            {Object.keys(edgeData.out).map((key) => (
              <li key={key}>
                {key}: {edgeData.out[key].amount}
              </li>
            ))}
          </ul>
        </>
      )}
      <button onClick={onClose}>Close</button>
    </Container>
  );
};

export default Tooltip;
