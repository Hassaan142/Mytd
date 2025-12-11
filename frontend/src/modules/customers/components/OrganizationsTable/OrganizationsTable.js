//@flow
import React, { PureComponent } from 'react';
import { T } from 'lib/lioness';
import sortBy from 'lodash/sortBy';
import map from 'lodash/map';
import { Table } from 'semantic-ui-react';
import { countries } from 'fixtures';

import type { Organization } from 'modules/auth/typedefs';
import type { Selection } from 'lib/comms_v2/typeDefs';

type Props = {
  organizations: Selection<Organization>,
  onGotoOrganization: (id: number) => void,
};

type State = {
  data: Organization[],
  direction: 'ascending' | 'descending',
  column?: string,
};

class OrganizationsTable extends PureComponent<Props, State> {
  handleSort = clickedColumn => () => {
    const { column, data, direction } = this.state;

    if (column !== clickedColumn) {
      this.setState({
        column: clickedColumn,
        data: sortBy(data, [clickedColumn]),
        direction: 'ascending',
      });

      return;
    }

    this.setState({
      data: data.reverse(),
      direction: direction === 'ascending' ? 'descending' : 'ascending',
    });
  };

  constructor(props) {
    super(props);
    this.state = {
      data: props.organizations,
      column: 'id',
      direction: 'ascending',
    };
  }

  componentDidUpdate(prevProps: Props) {
    if (this.props.organizations.length !== prevProps.organizations.length) {
      this.setState({ data: this.props.organizations });
    }
  }

  getHeaderCell = (
    label: SemanticShorthandContent,
    fieldName: string,
    column?: string,
    direction: 'ascending' | 'descending'
  ) => (
    <Table.HeaderCell
      sorted={column === fieldName ? direction : null}
      onClick={this.handleSort(fieldName)}
    >
      {label}
    </Table.HeaderCell>
  );

  render() {
    const { onGotoOrganization } = this.props;
    const { column, data, direction } = this.state;

    return (
      <Table sortable selectable>
        <Table.Header>
          <Table.Row>
            {this.getHeaderCell(<T>Id</T>, 'id', column, direction)}
            {this.getHeaderCell(<T>Master data id</T>, 'masterDataId', column, direction)}
            {this.getHeaderCell(<T>Name</T>, 'name', column, direction)}
            {this.getHeaderCell(<T>Location</T>, 'address.city', column, direction)}
            {this.getHeaderCell(<T>Country</T>, 'address.country', column, direction)}
            {this.getHeaderCell(<T>Timezone</T>, 'timezone', column, direction)}
            {this.getHeaderCell(<T>Unit</T>, 'unit', column, direction)}
            {this.getHeaderCell(<T># Accounts</T>, 'nUsers', column, direction)}
          </Table.Row>
        </Table.Header>
        <Table.Body>
          {map(
            data,
            ({ id, masterDataId, name, address, isBeingDeleted, nUsers, timezone, unit }) => {
              const countryRecord = countries.find(c => c[0] === address.countryCode);

              return (
                <Table.Row
                  key={id}
                  style={{ cursor: 'pointer', color: isBeingDeleted ? 'red' : 'inherit' }}
                  onClick={() => onGotoOrganization(id)}
                >
                  <Table.Cell>{id}</Table.Cell>
                  <Table.Cell>{masterDataId}</Table.Cell>
                  <Table.Cell>{name}</Table.Cell>
                  <Table.Cell>{address.city}</Table.Cell>
                  <Table.Cell>{countryRecord && countryRecord[1]}</Table.Cell>
                  <Table.Cell>{timezone}</Table.Cell>
                  <Table.Cell>{unit}</Table.Cell>
                  <Table.Cell>{nUsers}</Table.Cell>
                </Table.Row>
              );
            }
          )}
        </Table.Body>
      </Table>
    );
  }
}
export default OrganizationsTable;
