import styled from 'styled-components';

export const MainContainer = styled.div`
  display: flex;
  height: calc(100vh - 95px);
  overflow: hidden;
`;

MainContainer.displayName = 'MainContainer';

export const LeftContainer = styled.div`
  flex: 1 1 40%;
  overflow-y: hidden;
  min-width: 0;
  min-height: 0;
  @media (max-width: 1200px) {
    flex-basis: 50%;
  }
`;

export const LeftContent = styled.div`
  overflow-y: scroll;
  height: 100%;
`;

export const RightContainer = styled.div`
  flex: 4 4 60%;
  display: flex;
  @media (max-width: 1200px) {
    flex-basis: 50%;
  }
`;
