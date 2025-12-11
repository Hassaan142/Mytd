//@flow
import React from 'react';
import { default as DropzoneOrig } from 'react-dropzone';

import './styles.css';

type Props = {
  children: React$Node,
};

const Dropzone = (props: Props) => {
  const { children, ...rest } = props;
  return (
    <DropzoneOrig disabledClassName="dropzone-disabled" {...rest}>
      {children}
    </DropzoneOrig>
  );
};

export default Dropzone;
