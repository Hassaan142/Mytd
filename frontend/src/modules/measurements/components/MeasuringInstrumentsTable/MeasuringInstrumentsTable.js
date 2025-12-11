//@flow
import React, { PureComponent } from 'react';
import { T } from 'lib/lioness';
import get from 'lodash/get';
import sortBy from 'lodash/sortBy';
import map from 'lodash/map';
import { parse } from 'semver';
import { Label, Table, SemanticShorthandContent } from 'semantic-ui-react';
import type { JwtToken } from 'typedefs';
import type { MeasuringInstrument } from 'modules/measurements/typedefs';

type Props = {
  measuringInstruments: MeasuringInstrument[],
  onGotoMeasuringInstrument: (string, string) => void,
  tokenDecoded: JwtToken,
};

type State = {
  data: MeasuringInstrument[],
  direction: 'ascending' | 'descending',
  column?: string,
};

const columnSort = {
  serial: obj => parseInt(get(obj, 'serial', '').replace(/\D/g, '')),
  version: obj => parse(obj.version),
};

class MeasuringInstrumentsTable extends PureComponent<Props, State> {
  handleSort = (clickedColumn: string) => () => {
    const { column, data, direction } = this.state;

    if (column !== clickedColumn) {
      this.setState({
        column: clickedColumn,
        data: sortBy(data, get(columnSort, clickedColumn, [clickedColumn])),
        direction: 'ascending',
      });

      return;
    }

    this.setState({
      data: data.reverse(),
      direction: direction === 'ascending' ? 'descending' : 'ascending',
    });
  };

  constructor(props: Props) {
    super(props);
    this.state = {
      data: sortBy(props.measuringInstruments, columnSort.serial),
      column: 'serial',
      direction: 'ascending',
    };
  }

  componentDidUpdate(prevProps: Props) {
    if (this.props.measuringInstruments.length !== prevProps.measuringInstruments.length) {
      this.setState({ data: this.props.measuringInstruments });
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
    const { onGotoMeasuringInstrument, tokenDecoded } = this.props;
    const { column, data, direction } = this.state;

    return (
      <Table sortable selectable>
        <Table.Header>
          <Table.Row>
            {this.getHeaderCell(<T>Serial #</T>, 'serial', column, direction)}
            {this.getHeaderCell(<T>Version</T>, 'version', column, direction)}
            {this.getHeaderCell(<T>Instrument type</T>, 'instrumentType', column, direction)}
            {(tokenDecoded.isSuperuser || tokenDecoded.isDistributor) &&
              this.getHeaderCell(<T>Owner</T>, 'owner.name', column, direction)}
          </Table.Row>
        </Table.Header>
        <Table.Body>
          {/* map function is checking object properties even on empty data array sent by test */}
          {data.length > 0 &&
            map(data, ({ instrumentType, owner, serial, version, status }) => {
              return (
                <Table.Row
                  key={serial}
                  style={{ cursor: 'pointer' }}
                  onClick={() => onGotoMeasuringInstrument(serial, instrumentType, version)}
                >
                  <Table.Cell>{serial}</Table.Cell>
                  <Table.Cell>{version}</Table.Cell>
                  <Table.Cell>
                    {instrumentType}
                    {typeof status !== 'undefined' && (
                      <small style={{ marginLeft: 4 }}>
                        <Label color={status !== null ? 'grey' : 'brown'} key="operation_mode">
                          {status !== null ? status.operationMode : <T>Unprovisioned</T>}
                        </Label>
                      </small>
                    )}
                  </Table.Cell>
                  {(tokenDecoded.isSuperuser || tokenDecoded.isDistributor) && (
                    <Table.Cell>{owner ? owner.name : ''}</Table.Cell>
                  )}
                </Table.Row>
              );
            })}
        </Table.Body>
      </Table>
    );
  }
}

export default MeasuringInstrumentsTable;
