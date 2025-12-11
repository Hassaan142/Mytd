//@flow
import React from 'react';
import { Segment } from 'semantic-ui-react';
import { Outlet, Link } from 'react-router-dom';

import { Logo, Container, InnerContainer } from './Styled';

type Props = {
  children: React$Node,
};
const PublicAppLayout = (props: Props) => {
  const { children } = props;
  // $FlowFixMe
  const logoFilename = process.env.PUBLIC_URL + '/images/datacollect_logo.png';
  return (
    <Container>
      <Segment raised style={{ width: 600, margin: 8 }}>
        <InnerContainer>
          <Link to="/auth/login">
            <Logo>
              <img alt="Logo" src={logoFilename} />
            </Logo>
          </Link>
          {children}
          <Outlet /> 
        </InnerContainer>
      </Segment>
    </Container>
  );
};

export default PublicAppLayout;
