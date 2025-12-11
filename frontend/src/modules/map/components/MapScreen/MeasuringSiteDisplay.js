//@flow
import React, { Fragment } from 'react';
import { T, useTranslators } from 'lib/lioness';
import { Button, Grid, Header } from 'semantic-ui-react';
import MeasuringSitesSelect from 'modules/measurements/components/MeasuringSiteSelect';
import type { MeasuringSite } from 'modules/measurements/typedefs';
import { useDecodedJwtToken } from 'modules/app/components/Root';

type Props = {
  measuringSite?: MeasuringSite,
  onOpenCompareDialog?: Function,
  onCreateMeasuringSite: Function,
  onSelectMeasuringSite: number => void,
  onUploadMeasurementFile: (Array<*>) => void,
  onEditMeasuringSite: number => void,
  onDuplicateMeasuringSite: number => void,
};

const UploadBtn = ({ onClick }: { onClick: (Array<*>) => void }) => (
  <Button basic size="mini" content={<T>Upload</T>} color="green" icon="plus" onClick={onClick} />
);

const MeasuringSiteDisplay = (props: Props) => {
  const {
    measuringSite,
    // onOpenCompareDialog,
    onSelectMeasuringSite,
    onUploadMeasurementFile,
    onEditMeasuringSite,
    onDuplicateMeasuringSite,
  } = props;
  const { t } = useTranslators();
  const tokenDecoded = useDecodedJwtToken();
  const isSuperuser = tokenDecoded.isSuperuser;

  return (
    <Grid columns="equal" verticalAlign="middle" style={{ minHeight: 65 }}>
      <Grid.Row>
        <Grid.Column>
          <Header as="h4">
            <MeasuringSitesSelect
              selection
              search
              fluid
              clearable
              keyAttr="id"
              placeholder={t('Please choose a measuring site')}
              value={measuringSite ? measuringSite.id : ''}
              onChange={(e, { value }) => onSelectMeasuringSite(value)}
            />
          </Header>
        </Grid.Column>
        {!measuringSite && (
          <Grid.Column textAlign="right">
            <UploadBtn onClick={onUploadMeasurementFile} />
          </Grid.Column>
        )}
      </Grid.Row>
      {measuringSite && (
        <Grid.Row>
          <Grid.Column textAlign="right">
            {measuringSite && (
              <Fragment>
                {/*<Button basic size="mini" content={<T>Compare</T>} onClick={onOpenCompareDialog} />*/}
                <Button basic size="mini" content={<T>Edit</T>} onClick={onEditMeasuringSite} />
                {isSuperuser && (
                  <Button
                    basic
                    size="mini"
                    content={<T>Duplicate</T>}
                    onClick={onDuplicateMeasuringSite}
                  />
                )}
              </Fragment>
            )}
            <UploadBtn onClick={onUploadMeasurementFile} />
          </Grid.Column>
        </Grid.Row>
      )}
    </Grid>
  );
};

export default MeasuringSiteDisplay;
