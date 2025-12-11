//@flow
import React, { memo } from 'react';
import { Container, Label } from './Styled';

type Props = {
  width: number | string,
  title: string,
};

const ImagePlaceholder = (props: Props) => {
  const { width, title } = props;
  return (
    <Container width={width}>
      <Label>{title}</Label>
    </Container>
  );
};

export default memo(ImagePlaceholder, () => true);
