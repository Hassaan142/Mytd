//@flow
import React from 'react';
import { T, useTranslators } from 'lib/lioness';
import { Button, Icon, Modal } from 'semantic-ui-react';
import CrossingChart from 'modules/measurements/components/CrossingChart';
import { getEdgesForVehicleClasses } from 'modules/measurements/util';
import type { Measurement, MeasurementData } from 'modules/measurements/typedefs';
import { ObjectClasses, ONLY_VEHICLE_CLASSES } from '../../../../lib/constants';
import get from 'lodash/get';

type Props = {
  isOpen: boolean,
  measurementData: MeasurementData,
  measurement: Measurement,
  onClose: Function,
  chartClass: ObjectClasses.MOTOR_VEHICLE | ObjectClasses.BICYCLE | ObjectClasses.PEDESTRIAN,
};

const ChartOverlay = (props: Props) => {
  const {
    isOpen,
    measurementData,
    measurement,
    onClose,
    chartClass = ObjectClasses.MOTOR_VEHICLE,
  } = props;

  const { t } = useTranslators();

  return (
    <Modal open={isOpen} closeOnDocumentClick closeOnDimmerClick onClose={onClose}>
      <CrossingChart
        edgesData={
          chartClass === ObjectClasses.MOTOR_VEHICLE
            ? getEdgesForVehicleClasses(
                ONLY_VEHICLE_CLASSES,
                get(measurementData, 'vehicles.edges', {})
              )
            : chartClass === ObjectClasses.BICYCLE
            ? getEdgesForVehicleClasses(
                [ObjectClasses.BICYCLE],
                get(measurementData, 'bicycles.edges', {})
              )
            : getEdgesForVehicleClasses(
                [ObjectClasses.PEDESTRIAN],
                get(measurementData, 'pedestrians.edges', {})
              )
        }
        isLoadingMeasurementData={false}
        directionNames={
          chartClass === ObjectClasses.MOTOR_VEHICLE
            ? measurement && measurement.directionNames
            : chartClass === ObjectClasses.PEDESTRIAN
            ? measurement && measurement.directionNamesPedestriansCls
            : measurement && measurement.directionNames
        }
        directions={
          chartClass === ObjectClasses.MOTOR_VEHICLE
            ? measurement && measurement.directions
            : chartClass === ObjectClasses.PEDESTRIAN
            ? measurement && measurement.directionsPedestriansCls
            : measurement && measurement.directions
        }
        crossingChartTitle={
          chartClass === ObjectClasses.MOTOR_VEHICLE
            ? t('Vehicles Crossing chart')
            : chartClass === ObjectClasses.BICYCLE
            ? t('Bicycles Crossing chart')
            : t('Pedestrians Crossing chart')
        }
        size="100%"
        chartClass={chartClass}
      />
      <Modal.Actions>
        <Button primary onClick={onClose}>
          <Icon name="close" />
          <T>Close</T>
        </Button>
      </Modal.Actions>
    </Modal>
  );
};

export default ChartOverlay;
