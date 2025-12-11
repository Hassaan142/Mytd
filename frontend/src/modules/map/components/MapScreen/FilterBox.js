//@flow
import React, { memo, useState, useCallback, Fragment } from 'react';
import { Container, Dropdown, Segment } from 'semantic-ui-react';
import { useTranslators } from 'lib/lioness';

import { formatDateReadable } from 'i18n/util';
import MeasuringSiteDisplay from 'modules/map/components/MapScreen/MeasuringSiteDisplay';
import Geocoder from 'modules/map/components/Geocoder';
import { BiggerThanMobile } from 'modules/app/components/MediaQuery';
import DateRangeFilter from './DateRangeFilter';
import MarkedMeasurementsFilter from './MarkedMeasurementsFilter';
import CompareDialog from './CompareDialog';
import DuplicateDialog from './DuplicateDialog';

import type { DropdownValue } from 'modules/map/components/Geocoder';
import type { Measurement, MeasuringSite, Organization } from 'modules/measurements/typedefs';

type Props = {
  addressResults: DropdownValue[],
  geocoderQueryTemplate: string,
  measuringSite?: MeasuringSite,
  measuringSites: MeasuringSite[],
  measurements: Measurement[],
  markedMeasurements: number[],
  isSuperuser: boolean,
  selectedOrganization: number,
  organizationCollectionEntity: Organization,
  from?: Date,
  to?: Date,
  onSetAddress: Function,
  onSetAddressResults: Function,
  onCloseGeocoderDropdown: Function,
  onSetDateRange: Function,
  onAddMarkedMeasurement: Function,
  onRemoveMarkedMeasurement: Function,
  setSelectedOrganization: Function,
  setOffset: Function,
  onGotoComparison: (number, number) => void,
  onCreateMeasuringSite: Function,
  onSelectMeasuringSite: (number) => void,
  onUploadMeasurementFile: (number) => void,
  onEditMeasuringSite: (number) => void,
  onDuplicateMeasuringSite: (number) => void,
  resetPaginator: () => void,
};

const FilterBox = (props: Props) => {
  const {
    from,
    to,
    addressResults,
    measuringSite,
    measuringSites,
    measurements,
    markedMeasurements,
    geocoderQueryTemplate,
    onSetAddress,
    onSetAddressResults,
    onCloseGeocoderDropdown,
    onRemoveMarkedMeasurement,
    isSuperuser,
    selectedOrganization,
    organizationCollectionEntity,
    onGotoComparison,
    onCreateMeasuringSite,
    onSelectMeasuringSite,
    onUploadMeasurementFile,
    onSetDateRange,
    onEditMeasuringSite,
    onDuplicateMeasuringSite,
    setSelectedOrganization,
    resetPaginator,
  } = props;
  const [rangePickerOpen, setRangePickerOpen] = useState(false);
  const [compareDialogOpen, setCompareDialogOpen] = useState(false);
  const [duplicateDialogOpen, setDuplicateDialogOpen] = useState(false);
  const { t, locale } = useTranslators();

  const setDateRange = useCallback((from?: Date, to?: Date) => {
    onSetDateRange(from, to);
    setRangePickerOpen(false);
  }, []);

  const toggleRangePicker = useCallback(
    () => setRangePickerOpen(!rangePickerOpen),
    [rangePickerOpen]
  );
  const toggleCompareDialog = useCallback(
    () => setCompareDialogOpen(!compareDialogOpen),
    [compareDialogOpen]
  );
  const toggleDuplicateDialog = useCallback(
    () => setDuplicateDialogOpen(!duplicateDialogOpen),
    [duplicateDialogOpen]
  );

  const dateRangeStr =
    !!from && !!to ? `${formatDateReadable(from, locale)} - ${formatDateReadable(to, locale)}` : '';

  return (
    <Fragment>
      {!!measuringSite && compareDialogOpen && (
        <CompareDialog
          measuringSites={measuringSites}
          compareMeasuringSite={measuringSite.id}
          onCompare={(id: number) => onGotoComparison(measuringSite.id, id)}
          onClose={toggleCompareDialog}
        />
      )}
      {measuringSite && duplicateDialogOpen && (
        <DuplicateDialog
          onClose={toggleDuplicateDialog}
          onDuplicate={(id: number, organization) =>
            onDuplicateMeasuringSite(measuringSite.id, organization).then(() => {
              toggleDuplicateDialog();
            })
          }
          record={measuringSite}
        />
      )}
      <BiggerThanMobile>
        <Geocoder
          results={addressResults}
          queryTemplate={geocoderQueryTemplate}
          onSelectAddress={onSetAddress}
          onSetResults={onSetAddressResults}
          onCloseDropdown={onCloseGeocoderDropdown}
        />
        <Segment style={{ marginBottom: 0 }}>
          <MeasuringSiteDisplay
            measuringSite={measuringSite}
            onOpenCompareDialog={toggleCompareDialog}
            onCreateMeasuringSite={onCreateMeasuringSite}
            onSelectMeasuringSite={onSelectMeasuringSite}
            onUploadMeasurementFile={() =>
              onUploadMeasurementFile(measuringSite && measuringSite.id)
            }
            onEditMeasuringSite={() => onEditMeasuringSite(measuringSite.id)}
            onDuplicateMeasuringSite={toggleDuplicateDialog}
          />
        </Segment>
      </BiggerThanMobile>
      <Segment style={{ marginTop: 0, marginBottom: 0 }}>
        <DateRangeFilter
          isVisible={rangePickerOpen}
          dateRangeStr={dateRangeStr}
          onSetDateRange={setDateRange}
          onToggleRangePicker={toggleRangePicker}
        />
        <Container style={{ marginTop: 20 }} textAlign="right">
          {isSuperuser && !organizationCollectionEntity?.isLoading && (
            <Dropdown
              data-testid="list-organization" 
              name="organization filter"
              value={selectedOrganization}
              options={organizationCollectionEntity?.data?.map((item) => ({
                key: item.id,
                value: item.id,
                text: item.name,
              }))}
              onChange={(e, { value }) => {
                setSelectedOrganization(value);
                resetPaginator();
              }}
              placeholder={t('Select Organization')}
              search
              selection
              clearable
            />
          )}
        </Container>
      </Segment>
      {!!markedMeasurements && (
        <Segment style={{ marginTop: 0 }}>
          <MarkedMeasurementsFilter
            measurements={measurements}
            markedMeasurements={markedMeasurements}
            measuringSites={measuringSites}
            onRemoveMarkedMeasurement={onRemoveMarkedMeasurement}
          />
        </Segment>
      )}
    </Fragment>
  );
};

export default memo(FilterBox);
