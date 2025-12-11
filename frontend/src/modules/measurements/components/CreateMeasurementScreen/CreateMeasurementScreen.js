//@flow
import React from 'react';
import toNumber from 'lodash/toNumber';

import MeasurementWizard from 'modules/measurements/components/MeasurementWizard';

type Props = {
  initialMeasuringSiteId?: string,
};

const CreateMeasurementScreen = ({ initialMeasuringSiteId }: Props) => (
  <MeasurementWizard open={true} initialMeasuringSiteId={toNumber(initialMeasuringSiteId)} />
);

export default CreateMeasurementScreen;
