//@flow
import React, { useState, memo } from 'react';
import { T, useTranslators } from 'lib/lioness';
import sortBy from 'lodash/sortBy';
import map from 'lodash/map';
import { Table, Button } from 'semantic-ui-react';

import * as i18nUtil from 'i18n/util';
import { useDecodedJwtToken } from 'modules/app/components/Root';
import { MeasuringInstrumentUpdate } from 'modules/measurements/typedefs';
import { TableHeaderCellProps } from 'semantic-ui-react/dist/commonjs/collections/Table/TableHeaderCell';

type Props = {
  measuringInstrumentPatches: MeasuringInstrumentUpdate[],
};

type State = {
  data: MeasuringInstrumentUpdate[],
  direction: 'ascending' | 'descending',
  column?: string,
};

const MeasuringInstrumentUpdatesTable = (props: Props) => {
  const { measuringInstrumentUpdates } = props;
  const { locale } = useTranslators();
  const tokenDecoded = useDecodedJwtToken();
  const [state, setState] = useState<State>({
    data: measuringInstrumentUpdates,
    column: 'createdAt',
    direction: 'ascending',
  });
  const { column, data, direction } = state;

  const handleSort = (clickedColumn: string) => () => {
    if (column !== clickedColumn) {
      setState({
        column: clickedColumn,
        data: sortBy(data, [clickedColumn]),
        direction: 'ascending',
      });

      return;
    }

    setState({
      column: column,
      data: data.reverse(),
      direction: direction === 'ascending' ? 'descending' : 'ascending',
    });
  };

  const getHeaderCell = (
    label: string,
    fieldName: string,
    column?: string,
    direction: 'ascending' | 'descending',
    props: TableHeaderCellProps
  ) => (
    <Table.HeaderCell
      key={fieldName}
      sorted={column === fieldName ? direction : null}
      onClick={handleSort(fieldName)}
      {...props}
    >
      {label}
    </Table.HeaderCell>
  );

  return (
    <Table sortable selectable>
      <Table.Header>
        <Table.Row>
          {getHeaderCell(<T>Version</T>, 'update.version', column, direction)}
          {getHeaderCell(<T>Description</T>, 'update.description', column, direction)}
          {getHeaderCell(<T>Target instrument version</T>, 'update.versionExpr', column, direction)}
          {getHeaderCell(<T>Created at</T>, 'createdAt', column, direction)}
          <Table.HeaderCell textAlign="center">
            <T>Action</T>
          </Table.HeaderCell>
        </Table.Row>
      </Table.Header>
      <Table.Body>
        {map(
          data.filter((p) => tokenDecoded.isSuperuser || p.file),
          ({ update: { id, version, description, versionExpr }, file, createdAt }) => {
            return (
              <Table.Row key={id}>
                <Table.Cell>{version}</Table.Cell>
                <Table.Cell>{description}</Table.Cell>
                <Table.Cell>{versionExpr}</Table.Cell>
                <Table.Cell>
                  {i18nUtil.formatDateReadable(new Date(createdAt), locale, true)}
                </Table.Cell>
                {file && (
                  <Table.Cell collapsing textAlign="center" onClick={(e) => e.stopPropagation()}>
                    <Button icon="cloud download" as="a" href={file} download={file} />
                  </Table.Cell>
                )}
              </Table.Row>
            );
          }
        )}
      </Table.Body>
    </Table>
  );
};

export default memo(MeasuringInstrumentUpdatesTable);
