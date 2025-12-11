//@flow
import React from 'react';
import { Header } from 'semantic-ui-react';
import LeftRight from 'modules/app/components/LeftRight';
import SpeedTable from '../SpeedTable';
import type { VehicleClass, SpeedSet } from 'modules/measurements/typedefs';

type Props = {
  directionName1: string,
  directionName2: string,
  dataFromDirection1: { [VehicleClass]: SpeedSet },
  dataFromDirection2: { [VehicleClass]: SpeedSet },
  speedMetric: string,
  title: string,
};

/**
 * Important Note. Children will be used as adjacent (consequent table rows) data instead of actually being nested.
 * Use accordingly.
 */
const SpeedAnalysisTable = (props: Props, p2) => {
  const {
    directionName1,
    directionName2,
    dataFromDirection1,
    dataFromDirection2,
    speedMetric,
    title,
  } = props;
  return (
    <>
      <h4 style={{ marginLeft: 8 }}>{title}</h4>
      <LeftRight>
        <LeftRight.Cell>
          <Header size="small" style={{ marginLeft: 8 }}>
            {directionName1} ➔ {directionName2}
          </Header>
          <SpeedTable speedData={dataFromDirection1} speedMetric={speedMetric} />
        </LeftRight.Cell>
        <LeftRight.Cell>
          <Header size="small">
            {directionName2} ➔ {directionName1}
          </Header>
          <SpeedTable speedData={dataFromDirection2} speedMetric={speedMetric} />
        </LeftRight.Cell>
      </LeftRight>
    </>
  );
};

export default SpeedAnalysisTable;
