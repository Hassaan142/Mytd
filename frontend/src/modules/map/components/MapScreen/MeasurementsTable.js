//@flow
import React, { useEffect, useReducer } from 'react';
import { Table } from 'semantic-ui-react';
import { T } from 'lib/lioness';

import MeasurementsTableRow from './MeasurementsTableRow';
import type { Measurement, MeasuringSite } from 'modules/measurements/typedefs';

type Props = {
  measurements: Measurement[],
  measuringSites: MeasuringSite[],
  markedMeasurements?: number[],
  onHoverRow: (Measurement) => void,
  onExitRow: (Measurement) => void,
  onMarkMeasurement: (number) => void,
  onUnmarkMeasurement: (number) => void,
  onSelectMeasuringSite: (number) => void,
  onGotoMeasurement: (number) => void,
  onResetAllMeasurementMarkers: Function,
  onEditMeasurement: Function,
  onDeleteMeasurement: Function,
  onEditMeasuringSite: Function,
  handleGotoPage: Function,
  orderingExpression: string,
  setOrderingExpression: (sortingExpression: string) => void,
};

type TableDataRecord = {
  measurement: Measurement,
  measuringSites: MeasuringSite,
};

type TableState = {
  column: string,
  direction: 'asc' | 'desc' | '',
};

export type TableAction = {|
  type: 'CHANGE_SORT' | 'CHANGE_DATA',
  column: 'string',
  data: TableDataRecord[],
|};

const tableReducer = (state: TableState, action: TableAction) => {
  switch (action.type) {
    case 'CHANGE_SORT':
      const newDirection =
        state.column === action.column && state.direction === 'asc' ? 'desc' : 'asc';
      return {
        column: action.column,
        direction: newDirection,
      };
    default:
      throw new Error();
  }
};

const MeasurementsTable = (props: Props) => {
  const {
    measurements,
    markedMeasurements = [],
    measuringSites,
    onMarkMeasurement,
    onUnmarkMeasurement,
    onResetAllMeasurementMarkers,
    onSelectMeasuringSite,
    onGotoMeasurement,
    onHoverRow,
    onExitRow,
    onEditMeasurement,
    onDeleteMeasurement,
    onEditMeasuringSite,
    orderingExpression,
    setOrderingExpression,
  } = props;

  const [tableState, dispatch] = useReducer(tableReducer, {
    column: orderingExpression
      ? orderingExpression.startsWith('-')
        ? orderingExpression.substring(1)
        : orderingExpression
      : '',
    direction: orderingExpression ? (orderingExpression.startsWith('-') ? 'desc' : 'asc') : '',
  });

  const { column, direction } = tableState;

  useEffect(() => {
    if (column && direction) {
      setOrderingExpression(direction === 'desc' ? `-${column}` : column);
    }
  }, [column, direction, setOrderingExpression]);

  return (
    <>
      <Table selectable sortable>
        <Table.Header>
          <Table.Row>
            <Table.HeaderCell
              colSpan={2}
              textAlign="center"
              style={{ borderLeft: '0px' }}
              sorted={column === 'measuringSite.name' ? `${direction}ending` : null}
              onClick={() => dispatch({ type: 'CHANGE_SORT', column: 'measuringSite.name' })}
            >
              <T>Location</T>
            </Table.HeaderCell>
            <Table.HeaderCell
              colSpan={2}
              textAlign="center"
              style={{ borderLeft: '0px' }}
              sorted={column === 'dataStart' ? `${direction}ending` : null}
              onClick={() => dispatch({ type: 'CHANGE_SORT', column: 'dataStart' })}
            >
              <T>Measurement date</T>
            </Table.HeaderCell>
          </Table.Row>
        </Table.Header>
        <Table.Body>
          {measurements.map((measurement) => (
            <MeasurementsTableRow
              key={measurement.id}
              measurement={measurement}
              isMarked={markedMeasurements.includes(measurement.id)}
              measuringSite={
                measuringSites.find((site) => site.url === measurement.measuringSite) || {
                  name: 'No Site Selected',
                }
              }
              markedMeasurements={markedMeasurements}
              onMarkMeasurement={onMarkMeasurement}
              onUnmarkMeasurement={onUnmarkMeasurement}
              onHoverMeasurement={onHoverRow}
              onExitMeasurement={onExitRow}
              onSelectMeasuringSite={onSelectMeasuringSite}
              onResetAllMeasurementMarkers={onResetAllMeasurementMarkers}
              onGotoMeasurement={onGotoMeasurement}
              onEditMeasurement={onEditMeasurement}
              onDeleteMeasurement={onDeleteMeasurement}
              onEditMeasuringSite={() => onEditMeasuringSite(measurement.measuringSiteId)}
            />
          ))}
        </Table.Body>
      </Table>
    </>
  );
};
export default React.memo(MeasurementsTable);
