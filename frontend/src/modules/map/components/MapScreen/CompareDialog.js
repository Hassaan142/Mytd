//@flow
import React, { useState } from 'react';
import { T } from 'lib/lioness';
import { Button, Icon, Modal, Header, Dropdown } from 'semantic-ui-react';
import type { MeasuringSite } from 'modules/measurements/typedefs';

type Props = {
  compareMeasuringSite: MeasuringSite,
  measuringSites: MeasuringSite[],
  onClose: Function,
  onCompare: number => void,
};

const CompareDialog = (props: Props) => {
  const { compareMeasuringSite, measuringSites, onCompare, onClose } = props;
  const [selectedMeasuringSite, setSelectedMeasuringSite] = useState();
  const setMeasuringSite = (event: SyntheticEvent<*>, data: { value: number }) =>
    setSelectedMeasuringSite(data.value);

  const options = measuringSites
    .filter(site => site.id !== compareMeasuringSite)
    .map(site => ({
      key: site.id,
      value: site.id,
      text: site.name,
    }));
  return (
    <Modal open={true} onClose={onClose}>
      <Modal.Header>
        <T>Compare measuring sites</T>
      </Modal.Header>
      <Modal.Content>
        <Header size="small">
          <T>Choose measuring site for comparison</T>
        </Header>
        <Dropdown search selection options={options} onChange={setMeasuringSite} />
      </Modal.Content>
      <Modal.Actions>
        <Button onClick={onClose}>
          <T>Cancel</T>
        </Button>
        <Button
          primary
          disabled={!selectedMeasuringSite}
          onClick={() => selectedMeasuringSite && onCompare(selectedMeasuringSite)}
        >
          <T>Continue</T> <Icon name="arrow right" />
        </Button>
      </Modal.Actions>
    </Modal>
  );
};

export default CompareDialog;
