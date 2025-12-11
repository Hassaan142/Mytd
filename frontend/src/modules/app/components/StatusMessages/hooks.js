//@flow
import { useEffect, useState } from 'react';

export const useTimeoutVisibility = (initialState: boolean = true, ms: number = 2000) => {
  const [visible, setVisibility] = useState(initialState);
  useEffect(() => {
    const timeout = setTimeout(() => {
      setVisibility(!initialState);
    }, ms);
    return () => clearTimeout(timeout);
  }, [initialState, ms]);
  return visible;
};
