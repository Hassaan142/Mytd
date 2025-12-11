//@flow
import React from 'react';
import { Message } from 'semantic-ui-react';

type Props = {
  content: string,
  children?: React$Node,
};

const ErrorMessage = ({ content, children }: Props) => (
  <Message color="red" content={content}>
    {children}
  </Message>
);

export default ErrorMessage;
