//@flow
import React from 'react';
import { Container, Label, Bar } from './Styled';

type Props = {
  percent: number,
  label: string,
};

const ProgressBar = (props: Props) => {
  const { percent, label } = props;
  return (
    <Container>
      <Label>{label}</Label>
      <Bar percent={percent} />
    </Container>
  );
};

export default ProgressBar;
