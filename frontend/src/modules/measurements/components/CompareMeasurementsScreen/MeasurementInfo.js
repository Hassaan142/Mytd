//@flow
import React, { Fragment } from 'react';
import { T } from 'lib/lioness';
import { Header, Segment } from 'semantic-ui-react';
import { Colorbar } from './Styled';
import MeasurementBaseData from 'modules/measurements/components/MeasurementBaseData';
import LoadingSpinner from 'modules/app/components/LoadingSpinner';
import type { Measurement, MeasuringSite } from 'modules/measurements/typedefs';

type Props = {
  isLoading: boolean,
  measurement: Measurement,
  measuringSite: MeasuringSite,
  color: string,
};

const MeasurementInfo = (props: Props) => {
  const { isLoading, color, measurement, measuringSite } = props;
  return (
    <Segment>
      <Fragment>
        <Colorbar color={color} />
        <Header>
          <T>Measurement data</T>
        </Header>
        {isLoading ? (
          <LoadingSpinner />
        ) : (
          <MeasurementBaseData measurement={measurement} measuringSite={measuringSite} />
        )}
      </Fragment>
    </Segment>
  );
};

export default MeasurementInfo;
