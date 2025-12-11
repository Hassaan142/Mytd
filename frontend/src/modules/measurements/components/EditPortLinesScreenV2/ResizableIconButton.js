//@flow
import IconButton from '@material-ui/core/IconButton';
import React from 'react';
import { withStyles } from '@material-ui/core/styles';

const ResizableIcon = ({ classes, size, ...props }) => (
  <IconButton className={classes[size]} {...props} />
);

const styles = {
  small: {
    '& svg': {
      fontSize: 18,
    },
  },
  medium: {
    '& svg': {
      fontSize: 24,
    },
  },
  large: {
    '& svg': {
      fontSize: 32,
    },
  },
  extra_large: {
    '& svg': {
      fontSize: 64,
    },
  },
};

const ResizableIconButton = withStyles(styles)(ResizableIcon);

export { ResizableIconButton };
