//@flow
import React from 'react';
import get from 'lodash/get';
import { Table } from 'semantic-ui-react';
import type { SpeedSet } from 'modules/measurements/typedefs';

type Props = {
  speedData: SpeedSet,
  speedMetric: string,
};

const labelMap = {
  vavg: 'vAvg',
  vmax: 'vMax',
  vmin: 'vMin',
};

const SpeedTable = (props: Props) => {
  const { speedData, speedMetric = 'km/h' } = props;

  return (
    <Table>
      <Table.Body>
        {['vmin', 'vmax', 'vavg', 'v15', 'v50', 'v85'].map(key => (
          <Table.Row key={key}>
            <Table.Cell>{get(labelMap, key, key)}</Table.Cell>
            <Table.Cell>
              {speedData && typeof speedData[key] === 'number' ? (
                `${speedData[key].toFixed(1)} ${speedMetric}`
              ) : (
                <span>&mdash;</span>
              )}
            </Table.Cell>
          </Table.Row>
        ))}
      </Table.Body>
    </Table>
  );
};

export default SpeedTable;
