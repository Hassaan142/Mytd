//@flow
import React from 'react';
import { Segment, Tab } from 'semantic-ui-react';
import MeasurementODMatrixForm from './MeasurementODMatrixForm';
import type { Measurement } from 'modules/measurements/typedefs';
import type { Entity } from 'lib/comms_v2/typeDefs';

type Props = {
  measurementEntity: Entity<Measurement>,
  onSave: (values: *) => void,
  crudState: any,
};

const PaneEditMeasurementODMatrix = (props: Props) => {
  const { measurementEntity, onSave, crudState } = props;
  return (
    <Tab.Pane>
      <Segment basic>
        <MeasurementODMatrixForm
          entity={measurementEntity.data}
          dataSets={measurementEntity.data && measurementEntity.data.dataSets}
          onSave={onSave}
          isSaving={crudState.pending}
          isLoading={crudState.pending || measurementEntity.isLoading}
          isSuccess={!!crudState.isSuccess}
          hasErrors={Object.keys(crudState.updateError || {}).length > 0}
          saveErrors={crudState.updateError || {}}
        />
      </Segment>
    </Tab.Pane>
  );
};

export default PaneEditMeasurementODMatrix;
