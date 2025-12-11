//@flow
import React from 'react';
import { T } from 'lib/lioness';
import { Table } from 'semantic-ui-react';

const TableHeader = () => {
  return (
    <Table.Header>
      <Table.Row>
        <Table.HeaderCell>
          <T>ID</T>
        </Table.HeaderCell>
        <Table.HeaderCell>
          <T>E-Mail</T>
        </Table.HeaderCell>
        <Table.HeaderCell>
          <T>Created</T>
        </Table.HeaderCell>
        <Table.HeaderCell>
          <T>Role</T>
        </Table.HeaderCell>
        <Table.HeaderCell textAlign="center">
          <T>Activated</T>
        </Table.HeaderCell>
        <Table.HeaderCell />
      </Table.Row>
    </Table.Header>
  );
};

export default TableHeader;
