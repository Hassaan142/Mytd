import styled from 'styled-components';

export const LoadingContainer = styled.div`
  height: ${(props) => props.height || 'auto'};
  display: flex;
  justify-content: center;
  align-items: center;
`;
