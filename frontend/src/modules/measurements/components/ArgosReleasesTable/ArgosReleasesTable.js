//@flow
import React, { useState, memo, useRef, useEffect } from 'react';
import { T } from 'lib/lioness';
import sortBy from 'lodash/sortBy';
import map from 'lodash/map';
import { Table } from 'semantic-ui-react';

import { ArgosRelease } from 'modules/measurements/typedefs';

type Props = {
  argosReleases: ArgosRelease[],
  activeVersion: string,
};

type State = {
  data: ArgosRelease[],
  direction: 'ascending' | 'descending',
  column?: string,
};

const ArgosReleasesTable = (props: Props) => {
  const { argosReleases, activeVersion } = props;
  const myRef = useRef(null);
  const [state, setState] = useState<State>({
    data: argosReleases,
    column: 'createdAt',
    direction: 'ascending',
  });
  const { column, data, direction } = state;

  useEffect(() => {
    myRef.current !== null && myRef.current.scrollIntoView();
  }, []);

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
          {getHeaderCell(<T>ID</T>, 'id', column, direction)}
          {getHeaderCell(<T>Version</T>, 'version', column, direction)}
          {getHeaderCell(<T>Dependencies</T>, 'dependencies', column, direction)}
        </Table.Row>
      </Table.Header>
      <Table.Body>
        {map(data, ({ id, version, dependencies }) => {
          const deps = Object.keys(dependencies).map(key => {
            const item = dependencies[key];
            const version = item.version ? item.version : '';
            return key + ': ' + version;
          });
          return (
            <Table.Row key={id} active={version === activeVersion}>
              <Table.Cell>
                {version === activeVersion ? <span ref={myRef}>{id}</span> : id}
              </Table.Cell>
              <Table.Cell>{version}</Table.Cell>
              <Table.Cell>{deps.join(' | ')}</Table.Cell>
            </Table.Row>
          );
        })}
      </Table.Body>
    </Table>
  );
};

export default memo(ArgosReleasesTable);
