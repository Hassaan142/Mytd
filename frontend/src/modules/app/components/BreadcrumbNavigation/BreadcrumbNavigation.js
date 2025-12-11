//@flow
import React, { Fragment } from 'react';
import { NavLink } from 'react-router-dom';
import { Breadcrumb } from 'semantic-ui-react';
import { Container } from './Styled';
import type { BreadcrumbType } from 'modules/app/typedefs';

type Props = {
  breadcrumbs: BreadcrumbType[],
};

const BreadcrumbNavigation = (props: Props) => {
  const { breadcrumbs } = props;
  return (
    <Container>
      <Breadcrumb size="large">
        {breadcrumbs.map(({ match, key, breadcrumb }, index) => {
          return (
            <Fragment key={key}>
              <Breadcrumb.Section>
                {index < breadcrumbs.length - 1 ? (
                  <NavLink to={match.pathname}>{breadcrumb}</NavLink>
                ) : (
                  breadcrumb
                )}
              </Breadcrumb.Section>
              {index < breadcrumbs.length - 1 && <Breadcrumb.Divider icon="right angle" />}
            </Fragment>
          );
        })}
      </Breadcrumb>
    </Container>
  );
};

export default BreadcrumbNavigation;
