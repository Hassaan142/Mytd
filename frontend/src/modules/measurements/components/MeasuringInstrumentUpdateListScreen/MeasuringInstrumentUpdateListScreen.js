//@flow
import React from 'react';
import { T } from 'lib/lioness';
import { Header, Segment } from 'semantic-ui-react';
import * as actionCreators from 'modules/measurements/actionCreators';
import MeasuringInstrumentUpdatesTable from '../MeasuringInstrumentUpdatesTable';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';

type Props = {
  serial: string,
};

const MeasuringInstrumentUpdateListScreen = (props: Props) => {
  const { serial } = props;
  const updatesCollection = useGlobalSWR(actionCreators.getMeasuringInstrumentUpdates(serial));

  return (
    <Segment basic>
      <Header>
        <T>Updates</T>
      </Header>
      <LoadingOrErrorWrapper swrEntity={updatesCollection}>
        <MeasuringInstrumentUpdatesTable measuringInstrumentUpdates={updatesCollection.data} />
      </LoadingOrErrorWrapper>
    </Segment>
  );
};

export default MeasuringInstrumentUpdateListScreen;
