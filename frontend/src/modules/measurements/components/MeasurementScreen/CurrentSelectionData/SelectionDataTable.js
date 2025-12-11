//@flow
import React from 'react';
import { T } from 'lib/lioness';
import { Table } from 'semantic-ui-react';

type Props = {
  title: string,
  totalValue: number,
  children?: React$Node,
  percent?: number,
};

/**
 * Important Note. Children will be used as adjacent (consequent table rows) data instead of actually being nested.
 * Use accordingly.
 */
const SelectionDataTable = (props: Props, p2) => {
  const { title, totalValue, children, percent } = props;
  return (
    <>
      <h4 style={{ marginLeft: 8 }}>
        <T>{title}</T>
      </h4>
      <Table columns={16}>
        <Table.Body>
          <Table.Row>
            <Table.Cell width={6} positive>
              {title}
            </Table.Cell>
            <Table.Cell width={10} positive>
              {`${percent}%`} ({totalValue})
            </Table.Cell>
          </Table.Row>
          {children}
        </Table.Body>
      </Table>
    </>
  );
};

export default SelectionDataTable;
