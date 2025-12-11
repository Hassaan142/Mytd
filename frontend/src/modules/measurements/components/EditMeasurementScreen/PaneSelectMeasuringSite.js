//@flow
import React, { useCallback, useState } from 'react';
import { T } from 'lib/lioness';
import { Divider, Message, Tab } from 'semantic-ui-react';
import config from 'config';
import SaveButton from 'modules/app/components/Button/SaveButton';
import SelectMeasuringSiteScreen from 'modules/measurements/components/SelectMeasuringSiteScreen';
import type { Measurement } from 'modules/measurements/typedefs';
import type { Entity } from 'lib/comms_v2/typeDefs';

type Props = {
  measurementEntity: Entity<Measurement>,
  onSave: (values: *) => void,
  crudState: any,
  clearStateStatus: Function,
};

const PaneSelectMeasuringSite = (props: Props) => {
  const { measurementEntity, onSave, crudState, clearStateStatus } = props;
  const [measuringSiteId, setMeasuringSiteId] = useState();
  const measurement = measurementEntity.data ? measurementEntity.data : {};

  const onSelectMeasuringSite = useCallback(
    (id: number) => {
      clearStateStatus();
      setMeasuringSiteId(id);
    },
    [clearStateStatus]
  );

  const saveMeasuringSite = useCallback(() => {
    !!measuringSiteId && onSave({ measuringSiteId: measuringSiteId });
  }, [measuringSiteId, onSave]);

  return (
    <Tab.Pane>
      {!!crudState.updateResponse && (
        <Message color="green" content={<T>Measuring site has been accepted.</T>} />
      )}
      <SelectMeasuringSiteScreen
        config={config}
        initialMeasuringSiteId={measurement.measuringSiteId}
        onSelectMeasuringSite={onSelectMeasuringSite}
      />

      <Divider />
      <SaveButton
        content={<T>Accept</T>}
        loading={crudState.pending}
        disabled={
          crudState.pending || !measuringSiteId || measuringSiteId === measurement.measuringSiteId
        }
        onClick={saveMeasuringSite}
      />
    </Tab.Pane>
  );
};

export default PaneSelectMeasuringSite;
