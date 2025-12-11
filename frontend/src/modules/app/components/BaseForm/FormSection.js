//@flow
import React, { Fragment } from 'react';
import { Divider, Header, Icon } from 'semantic-ui-react';

type Props = {
  icon: string,
  title: string,
  leadingDivider?: boolean,
  headerSize?: string,
};

const FormSection = ({ title, leadingDivider = true, icon, headerSize = 'small' }: Props) => {
  return (
    <Fragment>
      {leadingDivider && <Divider />}
      <Header size={headerSize}>
        {icon && <Icon name={icon} />}
        <Header.Content>{title}</Header.Content>
      </Header>
    </Fragment>
  );
};

export default FormSection;
