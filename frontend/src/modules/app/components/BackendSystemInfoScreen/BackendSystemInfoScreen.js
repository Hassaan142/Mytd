//@flow
import React from 'react';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import * as actionCreators from 'modules/app/actionCreators';
import { Header, Segment } from 'semantic-ui-react';
import { BackendSystemInfo } from '../../typedefs';
import { FormSection } from '../BaseForm';
import { T } from 'lib/lioness';

const BackendSystemInfoScreen = () => {
  const backendSystemInfoEntity = useGlobalSWR(actionCreators.getBackendSystemInfo());
  const backendSystemInfo: BackendSystemInfo =
    backendSystemInfoEntity.data && backendSystemInfoEntity.data;

  return (
    <Segment basic>
      <FormSection title={<T>Backend</T>} leadingDivider={false} headerSize={'large'} />
      <Header size={'small'}>Counting Version: {backendSystemInfo?.countingVersion}</Header>
      <Header size={'small'}>Git Branch: {backendSystemInfo?.gitBranch}</Header>
      <Header size={'small'}>Git Commit: {backendSystemInfo?.gitCommitHash}</Header>
    </Segment>
  );
};

export default BackendSystemInfoScreen;
