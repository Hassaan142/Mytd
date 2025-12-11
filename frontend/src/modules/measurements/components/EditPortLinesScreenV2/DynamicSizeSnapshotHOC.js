//@flow
import React from 'react';
import RootRef from '@material-ui/core/RootRef';

export const DynamicSizeSnapshotHOC = (Component) => {
  class SnapshotHOC extends React.Component {
    constructor(props) {
      super(props);
      this.state = {
        width: 0,
        height: 0,
      };

      this.wrapperRef = React.createRef();
    }

    componentDidMount() {
      this.setDimensions();

      window.addEventListener('resize', this.setDimensions);
    }

    componentWillUnmount() {
      window.removeEventListener('resize', this.setDimensions);
    }

    setDimensions = () => {
      const ratio = 1.78;
      const width = this.wrapperRef.current.clientWidth;
      const menuHeight = 120;
      const height = width / ratio;
      if (height < window.innerHeight - menuHeight) {
        this.setState({ width, height });

        return;
      }

      const reducedHeight = window.innerHeight - menuHeight;
      this.setState({
        width: reducedHeight * ratio,
        height: reducedHeight,
      });
    };

    render() {
      const { innerRef, ...props } = this.props;

      // noinspection XmlDeprecatedElement
      return (
        <RootRef rootRef={this.wrapperRef}>
          <div>
            <Component ref={innerRef} {...props} {...this.state} />
          </div>
        </RootRef>
      );
    }
  }

  return React.forwardRef((props, ref) => <SnapshotHOC innerRef={ref} {...props} />);
};
