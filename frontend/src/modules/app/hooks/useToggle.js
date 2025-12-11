//@flow
import { useState } from 'react';

const useToggle = (initialState: boolean = false) => {
  const [toggleOn, toggle] = useState<boolean>(initialState);
  const show = () => toggle(true);
  const hide = () => toggle(false);
  return [toggleOn, toggle, show, hide];
};

export default useToggle;
