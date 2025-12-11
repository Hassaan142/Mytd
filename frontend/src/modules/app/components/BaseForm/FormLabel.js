//@flow
import React from 'react';

type Props = {
  forElem?: string,
  display: string,
  minWidth?: number,
  disableMargin?: Boolean,
};

const FormLabel = ({ forElem, display, minWidth, disableMargin = false }: Props) => {
  const minWidthValue = minWidth ? minWidth : 150;
  return (
    // eslint-disable-next-line 
    // jsx-a11y/label-has-for
    <label htmlFor={forElem} style={{ userSelect: "none", minWidth: minWidthValue, margin: disableMargin ? 0 : '' }}>
      {display}
    </label>
  );
};

export default FormLabel;
