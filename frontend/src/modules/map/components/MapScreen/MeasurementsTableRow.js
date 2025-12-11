//@flow
import React, { useState } from 'react';
import { useTranslators, T } from 'lib/lioness';
import { Icon, Table, Dropdown } from 'semantic-ui-react';

import { formatDateReadable } from 'i18n/util';
import { DoubleConfirmDelete } from 'modules/app/components/Confirm';
import type { Measurement, MeasuringSite } from 'modules/measurements/typedefs';

type Props = {
  history: any,
  measurement: Measurement,
  measuringSite: MeasuringSite,
  markedMeasurements: number[],
  isMarked: boolean,
  onHoverMeasurement: Measurement => void,
  onExitMeasurement: Measurement => void,
  onMarkMeasurement: number => void,
  onUnmarkMeasurement: number => void,
  onResetAllMeasurementMarkers: Function,
  onSelectMeasuringSite: number => void,
  onGotoMeasurement: (number, string) => void,
  onEditMeasurement: (number, string) => void,
  onDeleteMeasurement: (number, string) => void,
  onEditMeasuringSite: number => void,
};

const MeasurementsTableRow = (props: Props) => {
  const {
    measurement,
    measuringSite,
    isMarked,
    markedMeasurements,
    onHoverMeasurement,
    onExitMeasurement,
    onMarkMeasurement,
    onUnmarkMeasurement,
    onResetAllMeasurementMarkers,
    onSelectMeasuringSite,
    onGotoMeasurement,
    onEditMeasurement,
    onDeleteMeasurement,
    onEditMeasuringSite,
  } = props;
  const { t, locale } = useTranslators();
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false);
  const toggleDeleteDialog = () => setDeleteDialogOpen(!deleteDialogOpen);

  const gotoMeasurement = () => {
    measurement.isAccepted
      ? onGotoMeasurement(measurement.id, measurement.instrumentType)
      : onEditMeasurement(measurement.id, measurement.instrumentType);
  };

  return (
    <Table.Row
      title={!measurement.isAccepted ? t('Not edited') : undefined}
      onMouseOver={() => onHoverMeasurement(measurement)}
      onFocus={() => onHoverMeasurement(measurement)}
      onMouseOut={() => onExitMeasurement(measurement)}
      onBlur={() => onExitMeasurement(measurement)}
      positive={!measurement.isAccepted}
      style={{
        cursor: 'pointer',
        fontWeight: measurement.isAccepted ? 'regular' : 'bold',
      }}
    >
      <Table.Cell>
        {isMarked && <Icon name="tag" />}
        {!measurement.isAccepted && <Icon name="certificate" />}
      </Table.Cell>
      <Table.Cell onClick={gotoMeasurement}>
        {measurement.statusNeedsReview && <Icon name="exclamation triangle" color="yellow" />}
        {measuringSite.name}
      </Table.Cell>
      <Table.Cell onClick={gotoMeasurement}>
        {measurement.dataStart ? (
          `${formatDateReadable(measurement.dataStart, locale, true)} ${
            measurement.dataEnd ? ' - ' + formatDateReadable(measurement.dataEnd, locale, true) : ''
          }`
        ) : (
          <T>No data</T>
        )}
      </Table.Cell>
      <Table.Cell>
        <DoubleConfirmDelete
          isOpen={deleteDialogOpen}
          onClose={toggleDeleteDialog}
          onDelete={() => onDeleteMeasurement(measurement.id, measurement.instrumentType)}
        />
        <Dropdown pointing="right" floating icon="caret down">
          <Dropdown.Menu>
            <Dropdown.Item
              icon="folder open outline"
              onClick={gotoMeasurement}
              content={<T>Open</T>}
            />
            <Dropdown.Item
              icon="edit"
              content={<T>Edit</T>}
              onClick={() => onEditMeasurement(measurement.id, measurement.instrumentType)}
            />
            <Dropdown.Item icon="delete" content={<T>Delete</T>} onClick={toggleDeleteDialog} />
            <Dropdown.Item
              icon="sticky note outline"
              onClick={() =>
                isMarked ? onUnmarkMeasurement(measurement.id) : onMarkMeasurement(measurement.id)
              }
              content={isMarked ? <T>Unmark measurement</T> : <T>Mark measurement</T>}
            />
            <Dropdown.Divider />

            <Dropdown.Item
              icon="map"
              content={<T>Edit measuring site</T>}
              onClick={onEditMeasuringSite}
            />
            <Dropdown.Item
              icon="pin"
              content={<T>Select measuring site</T>}
              disabled={!measuringSite.id}
              onClick={() => measuringSite.id && onSelectMeasuringSite(measuringSite.id)}
            />
            <Dropdown.Divider />
            <Dropdown.Item
              disabled={markedMeasurements.length === 0}
              icon="close"
              content={<T>Unmark all measurements</T>}
              onClick={onResetAllMeasurementMarkers}
            />
          </Dropdown.Menu>
        </Dropdown>
      </Table.Cell>
    </Table.Row>
  );
};

export default MeasurementsTableRow;
