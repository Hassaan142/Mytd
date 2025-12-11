//@flow
import React from 'react';
import { Label } from 'semantic-ui-react';
type Props = {
  children?: React$Node,
  pointing: 'above' | 'below' | 'left' | 'right',
};

const FormTag = ({ children, pointing }: Props) => {
  return (
    <Label basic color="red" pointing={pointing}>
      <span>{children}</span>
    </Label>
  );
};

FormTag.defaultProps = {
  pointing: 'left',
};

export default FormTag;
