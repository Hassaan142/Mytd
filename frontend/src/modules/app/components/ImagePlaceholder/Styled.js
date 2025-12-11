import styled, { css } from 'styled-components';

export const Container = styled.div`
  min-height: 480px;
  display: flex;
  align-items: center;
  justify-content: center;
  background-color: #ddd;

  ${(props) => css`
    width: ${props.width};
  `};
`;

export const Label = styled.span`
  font-size: 20px;
  font-weight: bold;
`;
