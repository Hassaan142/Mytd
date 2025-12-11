//@flow
import React from 'react';
import { T } from 'lib/lioness';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import { Header, Segment } from 'semantic-ui-react';

import * as actionCreators from 'modules/measurements/actionCreators';
import ArgosReleasesTable from 'modules/measurements/components/ArgosReleasesTable';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';

type Props = {
  version: string,
};

const ArgosReleasesListScreen = ({ version }: Props) => {
  const releasesCollectionEntity = useGlobalSWR(actionCreators.getArgosReleases());
  return (
    <Segment basic>
      <Header>
        <T>Argos Releases</T>
      </Header>
      <LoadingOrErrorWrapper swrEntity={releasesCollectionEntity}>
        <ArgosReleasesTable argosReleases={releasesCollectionEntity.data} activeVersion={version} />
      </LoadingOrErrorWrapper>
    </Segment>
  );
};

export default ArgosReleasesListScreen;
