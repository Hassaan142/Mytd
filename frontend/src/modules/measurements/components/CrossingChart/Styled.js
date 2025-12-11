import styled, { css } from 'styled-components';

export const Container = styled.div`
  position: fixed;
  width: 200px;
  background-color: white;
  border: 1px black solid;
  padding: 8px;
  z-index: 1000;
  ${(props) => css`
    left: ${props.offset[0]}px;
    top: ${props.offset[1]}px;
  `};
`;
