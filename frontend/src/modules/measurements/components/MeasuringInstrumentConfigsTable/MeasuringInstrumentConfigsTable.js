//@flow
import React, { useState, memo } from 'react';
import { T, useTranslators } from 'lib/lioness';
import sortBy from 'lodash/sortBy';
import map from 'lodash/map';
import { Table, Button } from 'semantic-ui-react';

import * as i18nUtil from 'i18n/util';
import { useDecodedJwtToken } from 'modules/app/components/Root';
import type { MeasuringInstrumentConfig } from 'modules/measurements/typedefs';

type Props = {
  measuringInstrumentConfigs: MeasuringInstrumentConfig[],
  onGotoMeasuringInstrumentConfig: Function,
};

type State = {
  data: MeasuringInstrumentConfig[],
  direction: 'ascending' | 'descending',
  column?: string,
};

const MeasuringInstrumentConfigsTable = (props: Props) => {
  const { measuringInstrumentConfigs, onGotoMeasuringInstrumentConfig } = props;
  const { locale } = useTranslators();
  const tokenDecoded = useDecodedJwtToken();
  const [state, setState] = useState<State>({
    data: measuringInstrumentConfigs,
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
    direction: 'ascending' | 'descending'
  ) => (
    <Table.HeaderCell
      sorted={column === fieldName ? direction : null}
      onClick={handleSort(fieldName)}
    >
      {label}
    </Table.HeaderCell>
  );

  return (
    <Table sortable selectable>
      <Table.Header>
        <Table.Row>
          <Table.HeaderCell />
          {getHeaderCell(<T>Created at</T>, 'createdAt', column, direction)}
          {getHeaderCell(<T>Username</T>, 'guiUsername', column, direction)}
          {getHeaderCell(<T>Password</T>, 'guiPassword', column, direction)}
          {getHeaderCell(<T>Customer name</T>, 'guiCustomerName', column, direction)}
          {getHeaderCell(<T>Customer description</T>, 'guiCustomerDescription', column, direction)}
          {(tokenDecoded.isSuperuser || tokenDecoded.isDistributor) &&
            getHeaderCell(<T>Creator</T>, 'creator', column, direction)}
        </Table.Row>
      </Table.Header>
      <Table.Body>
        {map(
          data,
          ({
            id,
            file,
            guiUsername,
            guiPassword,
            guiCustomerName,
            guiCustomerDescription,
            creator,
            createdAt,
          }) => {
            return (
              <Table.Row
                key={id}
                style={{ cursor: 'pointer' }}
                onClick={() => onGotoMeasuringInstrumentConfig(id)}
              >
                <Table.Cell collapsing onClick={e => e.stopPropagation()}>
                  <Button icon="cloud download" as="a" href={file} download={file} />
                </Table.Cell>
                <Table.Cell>
                  {i18nUtil.formatDateReadable(new Date(createdAt), locale, true)}
                </Table.Cell>
                <Table.Cell>{guiUsername}</Table.Cell>
                <Table.Cell>{guiPassword}</Table.Cell>
                <Table.Cell>{guiCustomerName}</Table.Cell>
                <Table.Cell>{guiCustomerDescription}</Table.Cell>
                {(tokenDecoded.isSuperuser || tokenDecoded.isDistributor) && (
                  <Table.Cell>{creator ? creator.email : ''}</Table.Cell>
                )}
              </Table.Row>
            );
          }
        )}
      </Table.Body>
    </Table>
  );
};

export default memo(MeasuringInstrumentConfigsTable);
