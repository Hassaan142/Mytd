import styled, { css } from 'styled-components';

export const Container = styled.div`
  position: relative;
  width: 100%;
  height: 26px;
`;

export const Label = styled.div`
  position: absolute;
  display: inline-block;
  padding-left: 8px;
  top: 3px;
`;

// To avoid unknown props warnings, converting it into a component
const DivStyledAsBar = styled.div`
  border-radius: 4px;
  background-color: #ddd;
  transition: width 1s linear;
  height: 26px;
`;

export const Bar = (props: { percent: number }) => {
  return <DivStyledAsBar style={{ width: `${props.percent}%` }} />;
};
