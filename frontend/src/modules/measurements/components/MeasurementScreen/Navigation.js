//@flow
import React from 'react';
import { T, useTranslators } from 'lib/lioness';
import { useDecodedJwtToken } from 'modules/app/components/Root';
import { Button, Dropdown, Header } from 'semantic-ui-react';

type Props = {
  onGoBack: Function,
  onCreateReport?: Function,
  onCsvExport?: Function,
  onEditMeasuringSite: Function,
  onEditMeasurement: Function,
  onDuplicateMeasurement?: Function,
  isLoading: boolean,
  isLoadingCsv?: boolean,
};

const Navigation = (props: Props) => {
  const {
    onCreateReport,
    onCsvExport,
    onGoBack,
    onEditMeasuringSite,
    onEditMeasurement,
    onDuplicateMeasurement,
    isLoading,
    isLoadingCsv,
  } = props;

  const { t } = useTranslators();
  const tokenDecoded = useDecodedJwtToken();
  const isSuperuser = tokenDecoded.isSuperuser;

  return (
    <Header>
      <Button.Group basic>
        <Button basic icon="arrow left" content={<T>Back to the map</T>} onClick={onGoBack} />
        <Button
          basic
          icon="edit"
          disabled={isLoading}
          loading={isLoading}
          content={<T>Edit</T>}
          onClick={onEditMeasurement}
        />
        <Button
          basic
          icon="map"
          disabled={isLoading}
          loading={isLoading}
          content={<T>Measuring site</T>}
          onClick={onEditMeasuringSite}
        />
        {isSuperuser && !!onDuplicateMeasurement && (
          <Button
            basic
            icon="copy"
            disabled={isLoading}
            loading={isLoading}
            content={<T>Duplicate</T>}
            onClick={onDuplicateMeasurement}
          />
        )}
        {!!onCreateReport && (
          <Button
            basic
            icon="file pdf outline"
            disabled={isLoading}
            loading={isLoading}
            content={<T>Create report</T>}
            onClick={onCreateReport}
          />
        )}
        {!!onCsvExport && (
          <Dropdown
            button
            simple
            className="icon button basic"
            labeled
            icon="file outline"
            text={t('CSV Report')}
            disabled={isLoading || isLoadingCsv}
            loading={isLoading || isLoadingCsv}
          >
            <Dropdown.Menu>
              <Dropdown.Item
                text={t('Default')}
                icon="file outline"
                onClick={() => onCsvExport('default')}
              />
              <Dropdown.Item
                text={t('Default + intermediate stations')}
                icon="file outline"
                onClick={() => onCsvExport('default-w-intermediate-stations')}
              />
              <Dropdown.Item
                content={t('Default + Meta / VZA Web')}
                icon="file alternate outline"
                onClick={() => onCsvExport('default-w-meta')}
              />
              <Dropdown.Item
                text={t('Excel')}
                icon="file excel outline"
                onClick={() => onCsvExport('excel')}
              />
              <Dropdown.Item
                text={t('LISA+')}
                icon="file alternate outline"
                onClick={() => onCsvExport('lisa')}
              />
            </Dropdown.Menu>
          </Dropdown>
        )}
      </Button.Group>
    </Header>
  );
};

export default Navigation;
