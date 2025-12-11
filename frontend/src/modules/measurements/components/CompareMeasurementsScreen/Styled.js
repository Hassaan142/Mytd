import styled, { css } from 'styled-components';

export const Colorbar = styled.div`
  width: 100%;
  height: 12px;
  ${(props) => css`
    background-color: ${props.color};
  `};
`;
