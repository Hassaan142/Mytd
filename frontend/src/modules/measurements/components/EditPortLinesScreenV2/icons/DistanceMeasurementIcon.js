//@flow
import React from 'react';
import PropTypes from 'prop-types';
import { withStyles } from '@material-ui/core/styles';

const styles = (theme) => ({
  icon: {
    fill: theme.palette.primary.dark,
  },
});

class DistanceMeasurementIcon extends React.Component {
  render() {
    const { classes } = this.props;
    let color = this.props.color ? this.props.color : null;
    let classColor = this.props.color ? '' : classes.icon;

    return (
      <svg width="54" height="54" viewBox="0 0 24 24">
        <svg className={classColor} fill={color} viewBox="0 0 24 24">
          <path d="M3 17.25V21h3.75L17.81 9.94l-3.75-3.75L3 17.25zM20.71 7.04c.39-.39.39-1.02 0-1.41l-2.34-2.34c-.39-.39-1.02-.39-1.41 0l-1.83 1.83 3.75 3.75 1.83-1.83z" />
        </svg>
        <svg className={classColor} fill={color} viewBox="-24 -24 48 48">
          <path d="M17.66 17.66l-1.06 1.06-.71-.71 1.06-1.06-1.94-1.94-1.06 1.06-.71-.71 1.06-1.06-1.94-1.94-1.06 1.06-.71-.71 1.06-1.06L9.7 9.7l-1.06 1.06-.71-.71 1.06-1.06-1.94-1.94-1.06 1.06-.71-.71 1.06-1.06L4 4v14c0 1.1.9 2 2 2h14l-2.34-2.34zM7 17v-5.76L12.76 17H7z" />
        </svg>
      </svg>
    );
  }
}

DistanceMeasurementIcon.propTypes = {
  color: PropTypes.string,
};

export default withStyles(styles)(DistanceMeasurementIcon);
