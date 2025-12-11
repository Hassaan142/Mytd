//@flow
import React from 'react';
import { useDispatch } from 'react-redux';
import { T } from 'lib/lioness';
import { Header, Segment, Button } from 'semantic-ui-react';
import { push } from 'connected-react-router';
import * as actionCreators from 'modules/measurements/actionCreators';
import MeasuringInstrumentConfigsTable from 'modules/measurements/components/MeasuringInstrumentConfigsTable';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';

type Props = {
  serial: string,
  instrumentType: string,
};

const MeasuringInstrumentConfigListScreen = (props: Props) => {
  const { serial, instrumentType } = props;

  const dispatch = useDispatch();
  const configsCollection = useGlobalSWR(
    actionCreators.getMeasuringInstrumentConfigs(serial, instrumentType)
  );

  const onGotoMeasuringInstrumentConfig = (id: number) =>
    dispatch(push(`/measuring-instruments/${instrumentType}/edit/${serial}/configurations/${id}`));
  const onGoToCreateMeasuringInstrumentConfig = () =>
    dispatch(push(`/measuring-instruments/${instrumentType}/edit/${serial}/configurations/new`));

  return (
    <Segment basic>
      <Header>
        <T>Configurations</T>
      </Header>
      <Button
        basic
        icon="plus"
        content={<T>Create new configuration</T>}
        onClick={onGoToCreateMeasuringInstrumentConfig}
      />
      <LoadingOrErrorWrapper swrEntity={configsCollection}>
        <MeasuringInstrumentConfigsTable
          measuringInstrumentConfigs={configsCollection.data}
          onGotoMeasuringInstrumentConfig={onGotoMeasuringInstrumentConfig}
        />
      </LoadingOrErrorWrapper>
    </Segment>
  );
};

export default MeasuringInstrumentConfigListScreen;
