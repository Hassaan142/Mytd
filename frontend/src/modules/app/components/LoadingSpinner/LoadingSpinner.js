//@flow
import React from 'react';
import { Loader } from 'semantic-ui-react';
import { LoadingContainer } from './Styled';

type Props = {
  height?: string,
  loaderClassNameOverride?: string,
  loaderContent?: string,
};

const LoadingSpinner = ({ height, loaderClassNameOverride, loaderContent }: Props) => {
  return (
    <LoadingContainer height={height}>
      <Loader inline active content={loaderContent} className={loaderClassNameOverride} />
    </LoadingContainer>
  );
};
export default LoadingSpinner;
