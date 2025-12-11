//@flow
import React from 'react';
import { T, useTranslators } from 'lib/lioness';
import { Label, Icon, Header } from 'semantic-ui-react';

import { formatDateReadable } from 'i18n/util';
import { useDecodedJwtToken } from 'modules/app/components/Root';
import type { Measurement, MeasuringSite } from 'modules/measurements/typedefs';
import type { Locale } from 'typedefs';

type Props = {
  measurements: Measurement[],
  markedMeasurements: number[],
  measuringSites: MeasuringSite[],
  onRemoveMarkedMeasurement: number => void,
};

const getLabel = (
  measurement: Measurement,
  measuringSite: MeasuringSite,
  locale: Locale,
  tz: string
) =>
  `${measuringSite.name}, ${formatDateReadable(
    measurement.dataStart,
    locale
  )} - ${formatDateReadable(measurement.dataEnd, locale)}`;

const MarkedMeasurementsFilter = (props: Props) => {
  const { measurements, markedMeasurements, measuringSites, onRemoveMarkedMeasurement } = props;
  const { locale } = useTranslators();
  const tokenDecoded = useDecodedJwtToken();

  const augmented = markedMeasurements.reduce((acc, marked) => {
    const measurement = measurements.find(m => m.id === marked);
    if (measurement) {
      const measuringSite = measuringSites.find(site => site.url === measurement.measuringSite);
      if (measuringSite)
        acc.push({
          id: marked,
          label: getLabel(measurement, measuringSite, locale, tokenDecoded.timezone),
        });
    }
    return acc;
  }, []);

  return (
    <div>
      <Header size="small">
        <T>Marked measurements</T>
      </Header>
      {augmented.map(measurement => (
        <Label style={{ marginBottom: 4 }} key={measurement.id}>
          {measurement.label}
          <Icon name="close" onClick={() => onRemoveMarkedMeasurement(measurement.id)} />
        </Label>
      ))}
    </div>
  );
};

export default MarkedMeasurementsFilter;
