//@flow

import React, { Component, Fragment } from 'react';
import { Grid, Segment } from 'semantic-ui-react';

type Props = {
  children: React$Node,
  segmented?: boolean,
};

type CellProps = {
  children: React$Node,
  style?: *,
  segmented?: boolean,
  style?: *,
  width?: number,
};

class LeftRight extends Component<Props> {
  static Cell: * = (props: CellProps) => {
    const { children, style = {}, segmented, width = 8, ...rest } = props;
    const Wrapper = segmented ? Segment : Fragment;

    const wrapperProps =
      Wrapper === Segment ? { style: { display: 'flex', flexDirection: 'column' } } : {};

    return (
      <Grid.Column width={width} style={style} {...rest}>
        <Wrapper {...wrapperProps}>{children}</Wrapper>
      </Grid.Column>
    );
  };

  render() {
    const { children, segmented, ...rest } = this.props;
    return (
      <Grid columns={16} {...rest}>
        {React.Children.map(
          children,
          (child: *) => child && React.cloneElement(child, { segmented })
        )}
      </Grid>
    );
  }
}

export default LeftRight;
