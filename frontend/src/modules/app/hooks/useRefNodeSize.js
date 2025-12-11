//@flow
import { useCallback, useEffect, useState, useRef } from 'react';

const getSize = (node) => {
  return {
    width: node ? node.offsetWidth : undefined,
    height: node ? node.offsetHeight : undefined,
  };
};

const useRefNodeSize = () => {
  const nodeRef = useRef(null);
  const [windowSize, setWindowSize] = useState(getSize);

  const ref = useCallback((node) => {
    if (node !== null) {
      nodeRef.current = node;
      setWindowSize(getSize(nodeRef.current));
    }
  }, []);

  useEffect(() => {
    function handleResize() {
      setWindowSize(getSize(nodeRef.current));
    }

    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []); // Empty array ensures that effect is only run on mount and unmount

  return [ref, windowSize];
};

export default useRefNodeSize;
