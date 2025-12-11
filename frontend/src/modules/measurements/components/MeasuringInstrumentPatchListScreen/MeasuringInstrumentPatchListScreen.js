//@flow
import React, { useCallback } from 'react';
import { T } from 'lib/lioness';
import { Header, Segment } from 'semantic-ui-react';
import * as actionCreators from 'modules/measurements/actionCreators';
import MeasuringInstrumentPatchesTable from '../MeasuringInstrumentPatchesTable';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import { useGlobalAction } from 'lib/comms_v2/nonGetActions';
import LoadingOrErrorWrapper from 'modules/app/components/LoadingOrErrorWrapper';
import { useToasts } from 'react-toast-notifications';
import { useCrudResponseToasts } from '../../../app/hooks/crud';

type Props = {
  serial: string,
};

const MeasuringInstrumentPatchListScreen = (props: Props) => {
  const { serial } = props;
  const addToast = useToasts().addToast;
  const [addCrudSuccessToast, addCrudErrorToast] = useCrudResponseToasts(addToast);
  const patchesCollection = useGlobalSWR(actionCreators.getMeasuringInstrumentPatches(serial));
  const confirmMeasuringInstrumentPatch = useGlobalAction(
    actionCreators.confirmMeasuringInstrumentPatch
  );

  const onConfirmMeasuringInstrumentPatch = useCallback(
    (id: number) =>
      confirmMeasuringInstrumentPatch(id, serial)
        .then(response => {
          addCrudSuccessToast(
            <span>
              <T>Patch confirmed.</T>
            </span>
          );
        })
        .catch(response => {
          addCrudErrorToast(response, <T>Patch could not be confirmed.</T>);
        })
        .finally(() => {
          patchesCollection.mutate();
        }),
    [
      confirmMeasuringInstrumentPatch,
      serial,
      addCrudSuccessToast,
      addCrudErrorToast,
      patchesCollection,
    ]
  );

  return (
    <Segment basic>
      <Header>
        <T>Patches</T>
      </Header>
      <LoadingOrErrorWrapper swrEntity={patchesCollection}>
        <MeasuringInstrumentPatchesTable
          measuringInstrumentPatches={patchesCollection.data}
          onConfirmMeasuringInstrumentPatch={onConfirmMeasuringInstrumentPatch}
        />
      </LoadingOrErrorWrapper>
    </Segment>
  );
};

export default MeasuringInstrumentPatchListScreen;
