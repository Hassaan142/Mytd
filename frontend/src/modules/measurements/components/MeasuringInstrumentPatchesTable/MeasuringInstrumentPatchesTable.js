//@flow
import React, { useState, memo } from 'react';
import { T, useTranslators } from 'lib/lioness';
import sortBy from 'lodash/sortBy';
import map from 'lodash/map';
import { Table, Button, Icon, Confirm } from 'semantic-ui-react';

import * as i18nUtil from 'i18n/util';
import { useToggle } from 'modules/app/hooks';
import { useDecodedJwtToken } from 'modules/app/components/Root';
import { MeasuringInstrumentPatch } from 'modules/measurements/typedefs';
import { TableHeaderCellProps } from 'semantic-ui-react/dist/commonjs/collections/Table/TableHeaderCell';

type Props = {
  measuringInstrumentPatches: MeasuringInstrumentPatch[],
  onConfirmMeasuringInstrumentPatch: Function,
};

type State = {
  data: MeasuringInstrumentPatch[],
  direction: 'ascending' | 'descending',
  column?: string,
};

const MeasuringInstrumentPatchesTable = (props: Props) => {
  const { measuringInstrumentPatches, onConfirmMeasuringInstrumentPatch } = props;
  const { t, locale } = useTranslators();
  const tokenDecoded = useDecodedJwtToken();
  const [toggleConfirmPatch, , showConfirmPatch, hideConfirmPatch] = useToggle();
  const [state, setState] = useState<State>({
    data: measuringInstrumentPatches,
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
          {getHeaderCell(<T>Patch</T>, 'patch.level', column, direction)}
          {getHeaderCell(<T>Description</T>, 'patch.description', column, direction)}
          {getHeaderCell(<T>Target instrument version</T>, 'patch.versionExpr', column, direction)}
          {getHeaderCell(<T>Created at</T>, 'createdAt', column, direction)}
          {getHeaderCell(<T>Applied</T>, 'applied', column, direction, { textAlign: 'center' })}
          {tokenDecoded.isSuperuser && [
            getHeaderCell(
              <T>Old system user password</T>,
              'oldSystemUserPassword',
              column,
              direction
            ),
            getHeaderCell(
              <T>New system user password</T>,
              'newSystemUserPassword',
              column,
              direction
            ),
          ]}
          <Table.HeaderCell textAlign="center">
            <T>Action</T>
          </Table.HeaderCell>
        </Table.Row>
      </Table.Header>
      <Table.Body>
        {map(
          data.filter(p => tokenDecoded.isSuperuser || p.file),
          ({
            patch: { id, level, description, versionExpr },
            file,
            createdAt,
            applied,
            oldSystemUserPassword,
            newSystemUserPassword,
          }) => {
            return (
              <Table.Row key={id}>
                <Confirm
                  open={toggleConfirmPatch}
                  content={t('Apply patch')}
                  onCancel={e => {
                    e.stopPropagation();
                    return hideConfirmPatch();
                  }}
                  onConfirm={e => {
                    e.stopPropagation();
                    onConfirmMeasuringInstrumentPatch(id);
                  }}
                />
                <Table.Cell>{level}</Table.Cell>
                <Table.Cell>{description}</Table.Cell>
                <Table.Cell>{versionExpr}</Table.Cell>
                <Table.Cell>
                  {i18nUtil.formatDateReadable(new Date(createdAt), locale, true)}
                </Table.Cell>
                <Table.Cell textAlign="center">
                  <Icon name={applied ? 'check' : 'ban'} />
                </Table.Cell>
                {tokenDecoded.isSuperuser && [
                  <Table.Cell key="oldSystemUserPassword">{oldSystemUserPassword}</Table.Cell>,
                  <Table.Cell key="newSystemUserPassword">{newSystemUserPassword}</Table.Cell>,
                ]}
                {file && (
                  <Table.Cell collapsing textAlign="center" onClick={e => e.stopPropagation()}>
                    <Button icon="cloud download" as="a" href={file} download={file} />
                    {tokenDecoded.isSuperuser && (
                      <Button icon="check" disabled={applied} onClick={showConfirmPatch} />
                    )}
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

export default memo(MeasuringInstrumentPatchesTable);
