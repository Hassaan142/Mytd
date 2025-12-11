//@flow
import React from 'react';
import { useTranslators } from 'lib/lioness';
import { Table } from 'semantic-ui-react';

import * as i18nUtil from 'i18n/util';
import * as mapUtil from 'modules/map/util';
import type { Measurement, MeasuringSite } from 'modules/measurements/typedefs';

type Props = {
  measurement: Measurement,
  measuringSite: MeasuringSite,
};

const MeasurementBaseData = (props: Props) => {
  const { measurement, measuringSite } = props;
  const { t, locale } = useTranslators();

  const tableData = [
    [t('Measuring site'), <strong key="headline">{measuringSite.name}</strong>],
    [
      t('Address'),
      mapUtil.addressReadable(measuringSite.address || {}).trim() || t('not available'),
    ],
    [t('Start date'), i18nUtil.formatDateReadable(measurement.dataStart, locale, true)],
    [t('End date'), i18nUtil.formatDateReadable(measurement.dataEnd, locale, true)],
    [
      t('Device'),
      measurement.dataSets &&
        measurement.dataSets.length &&
        `${measurement.dataSets
          .map((ds) => ds.measuringInstrumentSerial)
          .join(', ')} (${measurement.instrumentType})`,
    ],
    [
      t('Coordinates'),
      measurement.coordinates
        ? mapUtil.coordinatesReadable(measurement.coordinates)
        : t('not available'),
    ],
    [t('Remark'), measurement.remark || '-'],
  ];

  return (
    <Table style={{ marginBottom: 8 }}>
      <Table.Body>
        {tableData.map((data, index) => (
          <Table.Row key={index}>
            <Table.Cell>{data[0]}</Table.Cell>
            <Table.Cell>{data[1]}</Table.Cell>
          </Table.Row>
        ))}
      </Table.Body>
    </Table>
  );
};

export default MeasurementBaseData;
