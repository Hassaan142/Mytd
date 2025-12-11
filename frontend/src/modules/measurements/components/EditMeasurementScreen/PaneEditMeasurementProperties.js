//@flow
import { ArgosMeasurement } from 'modules/measurements/typedefs';
import React from 'react';
import { Segment, Tab } from 'semantic-ui-react';
import Form from './Form';
import type { Measurement } from 'modules/measurements/typedefs';
import type { Entity } from 'lib/comms_v2/typeDefs';

type Props = {
  measurementEntity: Entity<Measurement | ArgosMeasurement>,
  onSave: (values: *) => void,
  onDelete: () => void,
  onGoBack: () => void,
  crudState: any,
};

const PaneEditMeasurementProperties = (props: Props) => {
  const { measurementEntity, onSave, onGoBack, onDelete, crudState } = props;
  return (
    <Tab.Pane>
      <Segment basic>
        <Form
          entity={measurementEntity.data}
          onSave={onSave}
          onDelete={onDelete}
          deleteDisabled={!measurementEntity.data?.canBeDeleted}
          onGoBack={onGoBack}
          isSaving={crudState.pending}
          isLoading={crudState.pending || measurementEntity.isLoading}
          isSuccess={!!crudState.isSuccess}
          hasErrors={Object.keys(crudState.updateError || crudState.deleteError || {}).length > 0}
          saveErrors={crudState.updateError || {}}
          deleteErrors={crudState.deleteError || {}}
        />
      </Segment>
    </Tab.Pane>
  );
};

export default PaneEditMeasurementProperties;
