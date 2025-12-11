//@flow
import React, { Fragment } from 'react';
import { Message, Transition } from 'semantic-ui-react';
import { useTimeoutVisibility } from './hooks';

type Props = {
  content: string,
  animation?: string,
  duration?: number,
  children?: React$Node,
};

const SuccessMessage = (props: Props) => {
  const { content, animation = 'fade', duration = 200, children } = props;
  const visible = useTimeoutVisibility();
  return (
    <Fragment>
      <Transition visible={visible} animation={animation} duration={duration}>
        <Message color="green" content={content}>
          {children}
        </Message>
      </Transition>
    </Fragment>
  );
};

export default SuccessMessage;
