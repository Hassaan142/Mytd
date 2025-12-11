//@flow
import React from 'react';
import { VEHICLE_CLASSES, VEHICLE_CLASSES_COLORS, VEHICLE_CLASSES_READABLE } from 'lib/constants';
import { T } from 'lib/lioness';

import VehicleClassesDropdown from 'modules/measurements/components/MeasurementScreen/VehicleClassesDropdown';

type Props = {
  name: string,
  disabled?: boolean,
  error?: *,
  value: string[],
  form: {
    setFieldValue: (string, string) => void,
  },
};

export const VEHICLE_CLASS_OPTIONS = VEHICLE_CLASSES.map(vc => ({
  key: VEHICLE_CLASSES.findIndex(vehicleClass => vehicleClass === vc),
  text: <T>{VEHICLE_CLASSES_READABLE[vc]}</T>,
  value: vc,
  label: {
    color: VEHICLE_CLASSES_COLORS[vc],
    empty: false,
    circular: false,
  },
}));

const VehicleClassesDropdownFormField = (props: Props) => {
  const {
    value,
    name,
    form: { setFieldValue },
    ...rest
  } = props;

  return (
    <VehicleClassesDropdown
      {...rest}
      options={VEHICLE_CLASS_OPTIONS}
      value={value}
      onChange={(e, { value }) => setFieldValue(name, value)}
    />
  );
};

export default VehicleClassesDropdownFormField;
