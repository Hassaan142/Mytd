//@flow
import React from 'react';
import { useTranslators } from 'lib/lioness';
import { Dropdown } from 'semantic-ui-react';

import { VEHICLE_CLASSES_COLORS } from 'lib/constants';

type Props = {
  value: any[],
  options: any[],
  onChange: Function,
  fullWidth?: boolean,
};

const VehicleClassesDropdown = (props: Props) => {
  const { value, options, onChange, fullWidth = false } = props;
  const { t } = useTranslators();
  return (
    <Dropdown
      renderLabel={label => ({
        color: VEHICLE_CLASSES_COLORS[label.value],
        content: label.text,
      })}
      fluid={fullWidth}
      placeholder={t('Vehicle classes')}
      multiple
      selection
      value={value}
      options={options}
      onChange={onChange}
    />
  );
};

export default VehicleClassesDropdown;
