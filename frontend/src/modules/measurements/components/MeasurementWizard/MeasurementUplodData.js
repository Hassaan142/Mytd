//@flow
import React from 'react';
import { useTranslators } from 'lib/lioness';
import { Table } from 'semantic-ui-react';

import * as i18nUtil from 'i18n/util';
import type { Measurement } from 'modules/measurements/typedefs';

type Props = {
  measurement: Measurement,
};

const MeasurementUploadData = (props: Props) => {
  const { measurement } = props;
  const { t, locale } = useTranslators();
  const tableData = [
    [t('Name'), measurement.name || t('Unknown')],
    [t('Time'), i18nUtil.formatDateReadable(measurement.measurementTime, locale, true)],
    [t('Instrument type'), measurement.instrumentType],
    [t('Serial'), measurement.measuringInstrumentSerial],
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

export default MeasurementUploadData;
