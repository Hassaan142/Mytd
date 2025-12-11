// @flow
import { useState } from 'react';

type Props = {
  children: (boolean, Function) => React$Node,
  initialIsOpen?: boolean,
};

const Toggle = (props: Props) => {
  const [isOpen, setIsOpen] = useState(props.initialIsOpen);
  const handleToggleClick = () => setIsOpen(!isOpen);

  return props.children(isOpen, handleToggleClick);
};

export default Toggle;
