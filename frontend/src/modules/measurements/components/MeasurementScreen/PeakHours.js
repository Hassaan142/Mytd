//@flow
import React, { Fragment } from 'react';
import get from 'lodash/get';
import { Table } from 'semantic-ui-react';
import { T, useTranslators } from 'lib/lioness';

import { formatDateReadable } from 'i18n/util';
import Toggle from 'modules/app/components/Toggle';
import LoadingSpinner from 'modules/app/components/LoadingSpinner';

import type { MeasurementDataFieldsForObjectClass } from 'modules/measurements/typedefs';

type Props = {
  measurementData: MeasurementDataFieldsForObjectClass,
  isLoadingMeasurementData: boolean,
};

const PeakHours = (props: Props) => {
  const { measurementData, isLoadingMeasurementData } = props;
  const { peakHours } = measurementData;
  const { locale } = useTranslators();

  if (isLoadingMeasurementData) {
    return <LoadingSpinner />;
  }

  return (
    <div>
      <h3>
        <T>Peak hours</T>{' '}
        <span style={{ fontSize: 'x-small' }}>
          <T>Motorized traffic only</T>
        </span>
      </h3>
      <Table singleLine>
        <Table.Header>
          <Table.Row>
            <Table.HeaderCell>
              <T>Phase</T>
            </Table.HeaderCell>
            <Table.HeaderCell>
              <T>Peak hour</T>
            </Table.HeaderCell>
            <Table.HeaderCell>
              <T>Amount</T>
            </Table.HeaderCell>
            <Table.HeaderCell>
              <T>PHF</T>
            </Table.HeaderCell>
          </Table.Row>
        </Table.Header>
        <Table.Body>
          {['morning', 'afternoon', 'evening'].map((phase, index) => {
            const peakHour = get(peakHours, phase);
            if (!peakHour) {
              return null;
            }

            return (
              <Toggle key={phase}>
                {(outerIsOpen, outerToggle) => {
                  const peakHour = peakHours[phase];
                  const peakHourStartDateTime = new Date(peakHour.datetime);
                  const peakHourEndDateTime = new Date(peakHourStartDateTime);
                  peakHourEndDateTime.setHours(peakHourEndDateTime.getHours() + 1);
                  const { edges } = peakHour;
                  return (
                    <Fragment>
                      <Table.Row positive>
                        <Table.Cell style={{ cursor: 'pointer' }} onClick={outerToggle}>
                          <strong>
                            {outerIsOpen ? '▼' : '▶'} <T>{phase}</T>
                          </strong>
                        </Table.Cell>
                        <Table.Cell>
                          {formatDateReadable(peakHourStartDateTime, locale, true)} –{' '}
                          {formatDateReadable(peakHourEndDateTime, locale, true)}
                        </Table.Cell>
                        <Table.Cell>{peakHour.total[0]}</Table.Cell>
                        <Table.Cell>{peakHour.total[1]}</Table.Cell>
                      </Table.Row>

                      {outerIsOpen &&
                        Object.keys(edges).map((from, fromIndex) => {
                          return (
                            <Toggle key={from}>
                              {(isOpen, toggle) => (
                                <Fragment>
                                  <Table.Row key={fromIndex}>
                                    <Table.Cell
                                      colSpan={2}
                                      onClick={toggle}
                                      style={{ cursor: 'pointer', paddingLeft: 32 }}
                                    >
                                      {isOpen ? '▼' : '▶'} {from}
                                    </Table.Cell>
                                    <Table.Cell>{edges[from].total[0]}</Table.Cell>
                                    <Table.Cell>{edges[from].total[1]}</Table.Cell>
                                  </Table.Row>
                                  {isOpen &&
                                    Object.keys(edges[from])
                                      .filter((key) => key !== 'total')
                                      .map((to, toIndex) => {
                                        return (
                                          <Table.Row key={`${fromIndex}-${toIndex}`}>
                                            <Table.Cell colSpan={2} style={{ paddingLeft: 64 }}>
                                              {from} → {to}
                                            </Table.Cell>
                                            <Table.Cell>{edges[from][to][0]}</Table.Cell>
                                            <Table.Cell>{edges[from][to][1]}</Table.Cell>
                                          </Table.Row>
                                        );
                                      })}
                                </Fragment>
                              )}
                            </Toggle>
                          );
                        })}
                    </Fragment>
                  );
                }}
              </Toggle>
            );
          })}
        </Table.Body>
      </Table>
    </div>
  );
};

export default PeakHours;
