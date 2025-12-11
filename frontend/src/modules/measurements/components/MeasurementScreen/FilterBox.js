//@flow
import React, { memo } from 'react';
import { T } from 'lib/lioness';
import VehicleClassesDropdown from './VehicleClassesDropdown';
import type { MeasurementDataGetFilters } from 'modules/measurements/typedefs';
import LoadingSpinner from 'modules/app/components/LoadingSpinner';
import type { Configuration } from 'modules/auth/typedefs';
import { VEHICLE_CLASSES_COLORS, VEHICLE_CLASSES_READABLE } from 'lib/constants';
import { VEHICLE_CLASS_OPTIONS } from './VehicleClassesDropdownFormField';

type Props = {
  heading?: string,
  filters: MeasurementDataGetFilters,
  vehicleClasses: string[],
  onChangeVehicleClasses: Function,
  configuration: Configuration,
  isLoadingConfiguration: boolean,
  fullWidth?: boolean,
};

const FilterBox = (props: Props) => {
  const {
    heading = 'Object classes',
    filters,
    vehicleClasses,
    onChangeVehicleClasses,
    configuration,
    isLoadingConfiguration,
    fullWidth = false,
  } = props;

  if (isLoadingConfiguration) {
    return <LoadingSpinner />;
  }

  const vehicleClassesOptions = (vehicleClasses || []).map((vc) => ({
    key: vehicleClasses.findIndex((vehicleClass) => vehicleClass === vc),
    text: <T>{VEHICLE_CLASSES_READABLE[vc]}</T>,
    value: vc,
    label: {
      style: { backgroundColor: VEHICLE_CLASSES_COLORS[vc] },
      empty: false,
      circular: false,
    },
  }));
  return (
    <div>
      {heading && (
        <h3>
          <T>{heading}</T>
        </h3>
      )}
      <VehicleClassesDropdown
        value={filters.vehicleClasses}
        onChange={onChangeVehicleClasses}
        fullWidth={fullWidth}
        options={
          !isLoadingConfiguration && configuration.vehicleGroups
            ? [
                ...vehicleClassesOptions,
                ...Object.entries(configuration.vehicleGroups)
                  .filter(
                    ([_, vehicleGroup]) =>
                      vehicleGroup.name && vehicleGroup.classes && vehicleGroup.classes.length
                  )
                  .map(([id, vehicleGroup], index) => ({
                    key: VEHICLE_CLASS_OPTIONS.length + index,
                    text: vehicleGroup.name,
                    value: id,
                    label: {
                      color: VEHICLE_CLASSES_COLORS[id],
                      empty: false,
                      circular: false,
                    },
                  })),
              ]
            : []
        }
      />
    </div>
  );
};

export default memo(FilterBox);
